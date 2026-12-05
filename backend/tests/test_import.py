from collections.abc import Iterator

from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from prospectlens.config import SportConfig
from prospectlens.db import models as m
from prospectlens.pipeline.importer import ensure_sport, import_provider
from prospectlens.pipeline.sync_config import sync_config
from prospectlens.providers.base import DataProvider, SeasonBundle
from prospectlens.providers.mock import MockProvider

COUNTED = (
    m.Match,
    m.Appearance,
    m.MatchEvent,
    m.PlayerSeasonStats,
    m.Player,
    m.PlayerTeamSeason,
    m.CompetitionSeason,
    m.MarketValueSnapshot,
    m.InjuryRecord,
)


def _counts(db: Session) -> dict[str, int]:
    return {t.__tablename__: db.scalar(select(func.count()).select_from(t)) or 0 for t in COUNTED}


def test_import_is_complete_and_idempotent(
    db: Session, cfg: SportConfig, tiny_bundles: list[SeasonBundle]
) -> None:
    sport_id = sync_config(db, cfg)
    import_provider(db, MockProvider(cfg, "tiny", seed=7), sport_id)
    first = _counts(db)

    assert first["match"] == sum(len(b.matches) for b in tiny_bundles)
    assert first["appearance"] == sum(len(b.appearances) for b in tiny_bundles)
    assert first["match_event"] == sum(len(b.events) for b in tiny_bundles)
    assert first["player"] == len({p.ext_id for b in tiny_bundles for p in b.players})
    assert first["competition_season"] == len(tiny_bundles)

    import_provider(db, MockProvider(cfg, "tiny", seed=7), sport_id)
    assert _counts(db) == first

    defs = db.scalars(select(m.MetricDefinition.code)).all()
    assert set(defs) == {x.code for x in cfg.metrics}
    loan = db.scalars(select(m.PlayerTeamSeason).where(m.PlayerTeamSeason.status == "loan")).first()
    assert loan is not None and loan.owner_team_id is not None


def test_healthz(db: Session) -> None:
    from prospectlens.api.main import app
    from prospectlens.db.session import get_engine

    get_engine.cache_clear()
    response = TestClient(app).get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": "ok"}


def _bundle(
    src_team: str, team_name: str, players: list[tuple[str, str, str]], season: str
) -> SeasonBundle:
    from datetime import date as d

    from prospectlens.providers.base import (
        CompetitionRec,
        PlayerRec,
        PlayerSeasonStatRec,
        SeasonRec,
        TeamRec,
    )

    year = int(season[:4])
    return SeasonBundle(
        CompetitionRec(f"{src_team}-B", "Serie B", "IT", 2, None),
        SeasonRec(season, d(year, 7, 1), d(year + 1, 6, 30)),
        frozenset({"player_stats_basic"}),
        teams=[TeamRec(src_team, team_name, "IT")],
        players=[
            PlayerRec(ext, first, last, d(2003, 6, 17), ("IT",), None, None, "DF")
            for ext, first, last in players
        ],
        stats=[
            PlayerSeasonStatRec(ext, src_team, 900, 10, 10, {"goals": 1.0}) for ext, *_ in players
        ],
    )


class _Provider(DataProvider):
    description = "prova"

    def __init__(self, source: str, bundles: list[SeasonBundle], match: bool) -> None:
        self.source, self._b, self.match_existing = source, bundles, match  # type: ignore[misc]

    def bundles(self) -> Iterator[SeasonBundle]:
        yield from self._b


def test_secondary_source_matches_existing_rows(db: Session) -> None:
    from prospectlens.providers.base import TransferRec

    sport_id = ensure_sport(db, "football", "Calcio")
    primary = _bundle("af-1", "Pisa", [("af-7", "Mario", "Rossi")], "2024-25")
    import_provider(db, _Provider("api-football", [primary], False), sport_id)

    second = _bundle(
        "hl-10", "Pisa SC", [("hl-70", "Mario", "Rossi"), ("hl-71", "Luca", "Bianchi")], "2025-26"
    )
    from datetime import date as d

    second.transfers = [TransferRec("hl-70", d(2025, 7, 1), "transfer", "Ascoli", "Pisa SC")]
    import_provider(db, _Provider("highlightly", [second], True), sport_id)
    import_provider(db, _Provider("highlightly", [second], True), sport_id)  # idempotente

    assert db.scalar(select(func.count()).select_from(m.Competition)) == 1  # una sola Serie B
    assert db.scalar(select(func.count()).select_from(m.Team)) == 1  # "Pisa SC" = "Pisa"
    mario = db.scalars(select(m.Player).where(m.Player.last_name == "Rossi")).all()
    assert len(mario) == 1 and mario[0].source == "api-football"
    seasons = db.scalars(
        select(m.PlayerSeasonStats.season_id).where(m.PlayerSeasonStats.player_id == mario[0].id)
    ).all()
    assert len(seasons) == 2  # storico continuo tra le due fonti
    assert db.scalar(select(func.count()).select_from(m.Player)) == 2  # Luca è nuovo
    tr = db.scalars(select(m.Transfer)).all()
    assert len(tr) == 1 and tr[0].player_id == mario[0].id


def test_plan_skips_inaccessible_entries(db: Session) -> None:
    """Una stagione fuori dal piano del fornitore non ferma le voci dopo di lei."""
    from prospectlens.cli import _run_plan

    sport_id = ensure_sport(db, "football", "Calcio")
    db.commit()  # come nel worker: lo sport è già salvato prima del piano

    class Broken(_Provider):
        def bundles(self) -> Iterator[SeasonBundle]:
            raise RuntimeError("errore del fornitore: {'plan': 'stagione non accessibile'}")
            yield  # pragma: no cover

    ok = _bundle("af-1", "Pisa", [("af-7", "Mario", "Rossi")], "2024-25")
    made: list[int] = []

    def make(leagues: list[int], season: int, extras: set[str]) -> DataProvider:
        made.append(season)
        if season == 2019:
            return Broken("api-football", [], False)
        return _Provider("api-football", [ok], False)

    _run_plan(db, sport_id, [([136], 2019, set()), ([136], 2024, set())], make)
    assert made == [2019, 2024]
    assert db.scalar(select(func.count()).select_from(m.Player)) == 1


def test_one_source_per_competition_season(db: Session) -> None:
    import pytest

    sport_id = ensure_sport(db, "football", "Calcio")
    hl = _bundle("hl-10", "Pisa", [("hl-70", "Mario", "Rossi")], "2026-27")
    import_provider(db, _Provider("highlightly", [hl], True), sport_id)
    import_provider(db, _Provider("highlightly", [hl], True), sport_id)  # stessa fonte: ok
    af = _bundle("af-1", "Pisa", [("af-7", "Mario", "Rossi")], "2026-27")
    with pytest.raises(ValueError, match="già importata da highlightly"):
        import_provider(db, _Provider("api-football", [af], False), sport_id)


def test_reimport_without_birth_date_keeps_it(db: Session) -> None:
    from dataclasses import replace

    sport_id = ensure_sport(db, "football", "Calcio")
    first = _bundle("af-1", "Pisa", [("af-7", "Mario", "Rossi")], "2024-25")
    import_provider(db, _Provider("api-football", [first], False), sport_id)
    again = _bundle("af-1", "Pisa", [("af-7", "Mario", "Rossi")], "2025-26")
    again.players = [replace(p, birth_date=None) for p in again.players]  # da formazione
    import_provider(db, _Provider("api-football", [again], False), sport_id)
    player = db.scalars(select(m.Player)).one()
    assert player.birth_date is not None


def test_import_without_match_details_keeps_appearances(db: Session) -> None:
    from datetime import UTC, datetime

    from prospectlens.providers.base import AppearanceRec, EventRec, MatchRec

    sport_id = ensure_sport(db, "football", "Calcio")
    full = _bundle("af-1", "Pisa", [("af-7", "Mario", "Rossi")], "2024-25")
    full.teams.append(
        __import__("prospectlens.providers.base", fromlist=["TeamRec"]).TeamRec(
            "af-2", "Lucca", "IT"
        )
    )
    full.matches = [MatchRec("f1", 1, datetime(2024, 9, 1, tzinfo=UTC), "af-1", "af-2", 1, 0)]
    full.appearances = [AppearanceRec("f1", "af-7", "af-1", True, 0, 90)]
    full.events = [EventRec("f1", "af-1", "af-7", None, 30, "goal")]
    import_provider(db, _Provider("api-football", [full], False), sport_id)

    base = _bundle("af-1", "Pisa", [("af-7", "Mario", "Rossi")], "2024-25")
    base.teams, base.matches = full.teams, full.matches  # stessa partita, senza dettaglio
    import_provider(db, _Provider("api-football", [base], False), sport_id)

    assert db.scalar(select(func.count()).select_from(m.Appearance)) == 1
    assert db.scalar(select(func.count()).select_from(m.MatchEvent)) == 1
