"""Import idempotente dei SeasonBundle nel database.

- Entità con ID esterno: upsert su (source, ext_id).
- Presenze ed eventi: cancellati e reinseriti per le partite del bundle.
- Ogni import crea una riga `data_source`: ogni dato sa da quale fonte e data arriva.
"""

import logging
import re
import unicodedata
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, func, insert, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from prospectlens.db import models as m
from prospectlens.providers.base import DataProvider, PlayerRec, SeasonBundle, TeamRec

log = logging.getLogger(__name__)

EU = frozenset(
    {
        "AT",
        "BE",
        "BG",
        "HR",
        "CY",
        "CZ",
        "DK",
        "EE",
        "FI",
        "FR",
        "DE",
        "GR",
        "HU",
        "IE",
        "IT",
        "LV",
        "LT",
        "LU",
        "MT",
        "NL",
        "PL",
        "PT",
        "RO",
        "SK",
        "SI",
        "ES",
        "SE",
    }
)
_MAX_PARAMS = 30_000
# parole che non distinguono una squadra: "FC Empoli" = "Empoli", "Pisa SC" = "Pisa"
_TEAM_NOISE = {"fc", "ac", "as", "us", "ss", "ssc", "sc", "cf", "afc", "acf", "calcio", "club"}


def _tokens(s: str) -> list[str]:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).split()


def team_key(name: str) -> str:
    return " ".join(sorted(t for t in _tokens(name) if t not in _TEAM_NOISE and not t.isdigit()))


@dataclass
class ImportReport:
    bundles: int = 0
    counts: dict[str, int] = field(default_factory=dict)

    def add(self, name: str, n: int) -> None:
        self.counts[name] = self.counts.get(name, 0) + n


def _upsert(
    session: Session,
    model: type[m.Base],
    rows: Sequence[dict[str, Any]],
    key: tuple[str, ...],
    returning: bool = True,
    keep: tuple[str, ...] = (),
) -> dict[tuple[Any, ...], int]:
    """INSERT ... ON CONFLICT (key) DO UPDATE. Restituisce chiave -> id. Le colonne in `keep`
    non si sovrascrivono con un valore vuoto (es. data di nascita già nota)."""
    unique = list({tuple(r[k] for k in key): r for r in rows}.values())
    ids: dict[tuple[Any, ...], int] = {}
    if not unique:
        return ids
    table = model.__table__
    cols = list(unique[0])
    size = max(1, _MAX_PARAMS // len(cols))
    for i in range(0, len(unique), size):
        stmt = pg_insert(model).values(unique[i : i + size])
        update = {
            c: func.coalesce(stmt.excluded[c], table.c[c]) if c in keep else stmt.excluded[c]
            for c in cols
            if c not in key
        }
        stmt = (
            stmt.on_conflict_do_update(index_elements=list(key), set_=update)
            if update
            else stmt.on_conflict_do_nothing(index_elements=list(key))
        )
        if returning:
            res = session.execute(stmt.returning(table.c.id, *(table.c[k] for k in key)))
            ids.update({tuple(row[1:]): row[0] for row in res})
        else:
            session.execute(stmt)
    return ids


def _bulk_insert(session: Session, model: type[m.Base], rows: list[dict[str, Any]]) -> None:
    if rows:
        session.execute(insert(model), rows)


def ensure_sport(session: Session, code: str, name: str) -> int:
    ids = _upsert(session, m.Sport, [{"code": code, "name": name}], ("code",))
    return ids[(code,)]


def import_provider(session: Session, provider: DataProvider, sport_id: int) -> ImportReport:
    source = m.DataSource(
        provider=provider.source,
        description=provider.description,
        license_note=provider.license_note,
    )
    session.add(source)
    session.flush()
    report = ImportReport()
    for bundle in provider.bundles():
        _import_bundle(
            session, bundle, provider.source, sport_id, source.id, report, provider.match_existing
        )
        session.commit()
        report.bundles += 1
    return report


def _countries(session: Session, codes: Iterable[str]) -> None:
    rows = [{"code": c, "is_eu": c in EU} for c in set(codes)]
    _upsert(session, m.Country, rows, ("code",), returning=False)


def _match_teams(session: Session, teams: list[TeamRec], src: str, sport_id: int) -> dict[str, int]:
    """Squadre di una fonte secondaria: alias già noto, oppure squadra esistente con lo stesso
    nome normalizzato (una sola). Altrimenti nessun abbinamento: si crea una squadra nuova."""
    out: dict[str, int] = dict(
        session.execute(
            select(m.TeamAlias.ext_id, m.TeamAlias.team_id).where(
                m.TeamAlias.source == src, m.TeamAlias.ext_id.in_([t.ext_id for t in teams])
            )
        ).all()
    )
    todo = [t for t in teams if t.ext_id not in out]
    if not todo:
        return out
    by_key: dict[str, list[int]] = defaultdict(list)
    for tid, name in session.execute(
        select(m.Team.id, m.Team.name).where(m.Team.sport_id == sport_id, m.Team.source != src)
    ):
        by_key[team_key(name)].append(tid)
    new = []
    for t in todo:
        found = by_key.get(team_key(t.name), [])
        if len(found) == 1:
            session.add(m.TeamAlias(source=src, ext_id=t.ext_id, team_id=found[0]))
            out[t.ext_id] = found[0]
        else:
            new.append(t)
    if new:
        log.warning("%d squadre di %s senza abbinamento: %s", len(new), src, [t.name for t in new])
        out |= {k[1]: v for k, v in _upsert_teams(session, new, src, sport_id).items()}
    return out


def _upsert_teams(
    session: Session, teams: list[TeamRec], src: str, sport_id: int
) -> dict[tuple[Any, ...], int]:
    return _upsert(
        session,
        m.Team,
        [
            {
                "sport_id": sport_id,
                "country_code": t.country_code,
                "source": src,
                "ext_id": t.ext_id,
                "name": t.name,
            }
            for t in teams
        ],
        ("source", "ext_id"),
    )


def _player_row(p: PlayerRec, src: str, sport_id: int) -> dict[str, Any]:
    return {
        "sport_id": sport_id,
        "source": src,
        "ext_id": p.ext_id,
        "first_name": p.first_name,
        "last_name": p.last_name,
        "birth_date": p.birth_date,
        "nationalities": list(p.nationalities),
        "foot": p.foot,
        "height_cm": p.height_cm,
        "primary_position": p.primary_position,
        "secondary_positions": list(p.secondary_positions),
    }


def _match_players(
    session: Session, players: list[PlayerRec], src: str, sport_id: int
) -> dict[str, int]:
    """Giocatori di una fonte secondaria: alias già noto, oppure un solo giocatore esistente
    con la stessa data di nascita e lo stesso nome (o un nome che contiene l'altro, es. con
    il secondo nome). Senza data di nascita o con più candidati: giocatore nuovo."""
    out: dict[str, int] = dict(
        session.execute(
            select(m.PlayerAlias.ext_id, m.PlayerAlias.player_id).where(
                m.PlayerAlias.source == src,
                m.PlayerAlias.ext_id.in_([p.ext_id for p in players]),
            )
        ).all()
    )
    todo = [p for p in players if p.ext_id not in out]
    births = {p.birth_date for p in todo if p.birth_date}
    by_birth: dict[Any, list[tuple[int, set[str]]]] = defaultdict(list)
    if births:
        for pid, fn, ln, bd in session.execute(
            select(m.Player.id, m.Player.first_name, m.Player.last_name, m.Player.birth_date).where(
                m.Player.sport_id == sport_id,
                m.Player.source != src,
                m.Player.birth_date.in_(births),
            )
        ):
            by_birth[bd].append((pid, set(_tokens(f"{fn} {ln}"))))
    new = []
    for p in todo:
        mine = set(_tokens(f"{p.first_name} {p.last_name}"))
        found = [
            pid for pid, toks in by_birth.get(p.birth_date, []) if mine <= toks or toks <= mine
        ]
        if len(found) == 1 and mine:
            session.add(m.PlayerAlias(source=src, ext_id=p.ext_id, player_id=found[0]))
            existing = session.get(m.Player, found[0])
            if existing is not None:  # completa solo i campi vuoti
                existing.foot = existing.foot or p.foot
                existing.height_cm = existing.height_cm or p.height_cm
            out[p.ext_id] = found[0]
        else:
            new.append(p)
    out |= {
        k[1]: v
        for k, v in _upsert(
            session, m.Player, [_player_row(p, src, sport_id) for p in new], ("source", "ext_id")
        ).items()
    }
    return out


def _import_bundle(
    session: Session,
    b: SeasonBundle,
    src: str,
    sport_id: int,
    source_id: int,
    report: ImportReport,
    match_existing: bool = False,
) -> None:
    c = b.competition
    _countries(
        session,
        [
            c.country_code,
            *(t.country_code for t in b.teams),
            *(n for p in b.players for n in p.nationalities),
        ],
    )
    season_id = _upsert(
        session,
        m.Season,
        [
            {
                "sport_id": sport_id,
                "label": b.season.label,
                "start_date": b.season.start,
                "end_date": b.season.end,
            }
        ],
        ("sport_id", "label"),
    )[(sport_id, b.season.label)]
    # stessa competizione se nome e girone coincidono, qualunque sia la fonte: la Serie A di
    # API-Football e quella di Highlightly sono una sola competizione
    existing = session.scalar(
        select(m.Competition.id).where(
            m.Competition.sport_id == sport_id,
            m.Competition.name == c.name,
            m.Competition.group_code.is_not_distinct_from(c.group_code),
        )
    )
    comp_id = (
        existing
        or _upsert(
            session,
            m.Competition,
            [
                {
                    "sport_id": sport_id,
                    "country_code": c.country_code,
                    "source": src,
                    "ext_id": c.ext_id,
                    "name": c.name,
                    "group_code": c.group_code,
                    "level": c.level,
                }
            ],
            ("source", "ext_id"),
        )[(src, c.ext_id)]
    )
    # una sola fonte per competizione e stagione: due fonti conterebbero le partite due volte
    # e si sovrascriverebbero le statistiche stagionali con definizioni diverse
    owner = session.scalar(
        select(m.DataSource.provider)
        .join(m.CompetitionSeason, m.CompetitionSeason.source_id == m.DataSource.id)
        .where(
            m.CompetitionSeason.competition_id == comp_id,
            m.CompetitionSeason.season_id == season_id,
        )
    )
    if owner is not None and owner != src:
        raise ValueError(
            f"{c.name} {b.season.label} è già importata da {owner}: fonte {src} saltata"
        )
    _upsert(
        session,
        m.CompetitionSeason,
        [
            {
                "competition_id": comp_id,
                "season_id": season_id,
                "data_types": sorted(b.data_types),
                "under_rules": b.under_rules,
                "source_id": source_id,
            }
        ],
        ("competition_id", "season_id"),
        returning=False,
    )

    team_ids = (
        _match_teams(session, b.teams, src, sport_id)
        if match_existing
        else {k[1]: v for k, v in _upsert_teams(session, b.teams, src, sport_id).items()}
    )
    owner_exts = {s.owner_team_ext for s in b.squad if s.owner_team_ext} - set(team_ids)
    if owner_exts:  # club proprietari dei prestiti, importati con un altro bundle
        rows = session.execute(
            select(m.Team.ext_id, m.Team.id).where(
                m.Team.source == src, m.Team.ext_id.in_(owner_exts)
            )
        )
        team_ids |= {ext: tid for ext, tid in rows}
    player_ids = (
        _match_players(session, b.players, src, sport_id)
        if match_existing
        else {
            k[1]: v
            for k, v in _upsert(
                session,
                m.Player,
                [_player_row(p, src, sport_id) for p in b.players],
                ("source", "ext_id"),
                keep=("birth_date", "height_cm", "foot"),
            ).items()
        }
    )
    scope = {"competition_id": comp_id, "season_id": season_id}

    _upsert(
        session,
        m.PlayerTeamSeason,
        [
            {
                "player_id": player_ids[s.player_ext],
                "team_id": team_ids[s.team_ext],
                **scope,
                "status": s.status,
                "owner_team_id": team_ids.get(s.owner_team_ext or ""),
                "contract_until": s.contract_until,
            }
            for s in b.squad
        ],
        ("player_id", "team_id", "competition_id", "season_id"),
        returning=False,
    )

    match_ids = {
        k[1]: v
        for k, v in _upsert(
            session,
            m.Match,
            [
                {
                    **scope,
                    "source": src,
                    "ext_id": x.ext_id,
                    "matchday": x.matchday,
                    "kickoff": x.kickoff,
                    "home_team_id": team_ids[x.home_ext],
                    "away_team_id": team_ids[x.away_ext],
                    "home_goals": x.home_goals,
                    "away_goals": x.away_goals,
                    "source_id": source_id,
                }
                for x in b.matches
            ],
            ("source", "ext_id"),
        ).items()
    }
    ids = list(match_ids.values())
    # presenze ed eventi si sostituiscono solo se il bundle li porta: un import senza dettaglio
    # partite (base o `:transfers`) non deve cancellare quelli già salvati
    if b.appearances or b.events:
        session.execute(delete(m.Appearance).where(m.Appearance.match_id.in_(ids)))
        session.execute(delete(m.MatchEvent).where(m.MatchEvent.match_id.in_(ids)))

    def pid(ext: str | None) -> int | None:
        return player_ids[ext] if ext else None

    _bulk_insert(
        session,
        m.Appearance,
        [
            {
                "match_id": match_ids[a.match_ext],
                "player_id": player_ids[a.player_ext],
                "team_id": team_ids[a.team_ext],
                "started": a.started,
                "minute_in": a.minute_in,
                "minute_out": a.minute_out,
            }
            for a in b.appearances
        ],
    )
    _bulk_insert(
        session,
        m.MatchEvent,
        [
            {
                "match_id": match_ids[e.match_ext],
                "team_id": team_ids[e.team_ext],
                "player_id": pid(e.player_ext),
                "related_player_id": pid(e.related_player_ext),
                "minute": e.minute,
                "type": e.type,
            }
            for e in b.events
        ],
    )
    _upsert(
        session,
        m.PlayerSeasonStats,
        [
            {
                "player_id": player_ids[s.player_ext],
                "team_id": team_ids[s.team_ext],
                **scope,
                "minutes": s.minutes,
                "appearances": s.appearances,
                "starts": s.starts,
                "raw": s.stats,
                "source_id": source_id,
            }
            for s in b.stats
        ],
        ("player_id", "team_id", "competition_id", "season_id"),
        returning=False,
    )
    _upsert(
        session,
        m.MarketValueSnapshot,
        [
            {
                "player_id": player_ids[v.player_ext],
                "value_eur": v.value_eur,
                "observed_on": v.observed_on,
                "source_id": source_id,
            }
            for v in b.market_values
        ],
        ("player_id", "observed_on"),
        returning=False,
    )
    _upsert(
        session,
        m.InjuryRecord,
        [
            {
                "player_id": player_ids[i.player_ext],
                "start_date": i.start,
                "end_date": i.end,
                "injury_type": i.injury_type,
                "source_id": source_id,
            }
            for i in b.injuries
        ],
        ("player_id", "start_date"),
        returning=False,
    )

    _import_transfers(session, b, src, team_ids, player_ids, source_id)

    for name, n in (
        ("matches", len(b.matches)),
        ("transfers", len(b.transfers)),
        ("appearances", len(b.appearances)),
        ("events", len(b.events)),
        ("stats", len(b.stats)),
    ):
        report.add(name, n)


def _import_transfers(
    session: Session,
    b: SeasonBundle,
    src: str,
    team_ids: dict[str, int],
    player_ids: dict[str, int],
    source_id: int,
) -> None:
    """Trasferimenti del bundle. Giocatori e squadre fuori dal bundle si cercano tra quelli
    già importati dalla stessa fonte; trasferimenti di giocatori sconosciuti si saltano."""
    if not b.transfers:
        return
    exts = {t.player_ext for t in b.transfers} - set(player_ids)
    known = dict(
        session.execute(
            select(m.Player.ext_id, m.Player.id).where(
                m.Player.source == src, m.Player.ext_id.in_(exts)
            )
        ).all()
    ) | dict(
        session.execute(
            select(m.PlayerAlias.ext_id, m.PlayerAlias.player_id).where(
                m.PlayerAlias.source == src, m.PlayerAlias.ext_id.in_(exts)
            )
        ).all()
    )
    teams = {ext for t in b.transfers for ext in (t.from_team_ext, t.to_team_ext) if ext} - set(
        team_ids
    )
    team_known = dict(
        session.execute(
            select(m.Team.ext_id, m.Team.id).where(m.Team.source == src, m.Team.ext_id.in_(teams))
        ).all()
    )
    pids, tids = player_ids | known, team_ids | team_known
    _upsert(
        session,
        m.Transfer,
        [
            {
                "player_id": pids[t.player_ext],
                "on_date": t.on,
                "type": t.type,
                "from_team_name": t.from_team_name,
                "to_team_name": t.to_team_name,
                "from_team_id": tids.get(t.from_team_ext or ""),
                "to_team_id": tids.get(t.to_team_ext or ""),
                "source_id": source_id,
            }
            for t in b.transfers
            if t.player_ext in pids
        ],
        ("player_id", "on_date", "to_team_name"),
        returning=False,
    )
