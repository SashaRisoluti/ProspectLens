"""Highlightly: fonte secondaria per la stagione corrente di Serie A e Serie B.

Verificato nel passo 0 (docs/highlightly-coverage.md): per Serie A e B ci sono risultati,
statistiche per partita e giocatore (anche avanzate) e profili con data di nascita, piede,
altezza, ruolo e trasferimenti. Non ci sono la Serie C di campionato né la Primavera 1.

Dati per (campionato, stagione):
- /matches?leagueId&season (100 per pagina): calendario e risultati;
- /box-score/{matchId} per ogni partita conclusa: minuti e statistiche per giocatore, che
  si sommano sulla stagione;
- /players/{id} per ogni giocatore che ha giocato: anagrafica e trasferimenti.

Giocatori, squadre e competizioni si abbinano a quelli di API-Football (`match_existing`).
Per aggiungere un campionato (es. la Serie C a fine anno) basta una riga in COMPETITIONS e
una voce in HIGHLIGHTLY_IMPORT_PLAN.
"""

import hashlib
import http.client
import json
import logging
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from prospectlens.providers.api_football_client import BudgetExhausted
from prospectlens.providers.base import (
    CompetitionRec,
    DataProvider,
    MatchRec,
    PlayerRec,
    PlayerSeasonStatRec,
    SeasonBundle,
    SeasonRec,
    TeamRec,
    TransferRec,
)

log = logging.getLogger(__name__)
BASE_URL = "https://soccer.highlightly.net"

# Nome del campionato in Highlightly -> (nostro nome, livello). Stesso nome delle
# competizioni di API-Football, così l'importer le riconosce come le stesse.
COMPETITIONS = {
    "Serie A": ("Serie A", 1),
    "Serie B": ("Serie B", 2),
}
FINISHED = {"Finished", "Finished after penalties", "Finished after extra time"}
# ruolo nel box score (macro) e nel profilo (specifico)
MACRO = {"Goalkeeper": "GK", "Defender": "DF", "Midfielder": "MF", "Forward": "FW"}
SPECIFIC = {
    "Goalkeeper": "GK",
    "Centre-Back": "CB",
    "Left-Back": "FB",
    "Right-Back": "FB",
    "Defensive Midfield": "DM",
    "Central Midfield": "CM",
    "Left Midfield": "W",
    "Right Midfield": "W",
    "Attacking Midfield": "AM",
    "Left Winger": "W",
    "Right Winger": "W",
    "Centre-Forward": "ST",
    "Second Striker": "ST",
}


class HighlightlyError(RuntimeError):
    pass


def api_key_from_env() -> str:
    key = os.environ.get("API_HIGHLIGHTLY_KEY", "").strip().strip("'\"")
    if not key:
        raise HighlightlyError("API_HIGHLIGHTLY_KEY non impostata in .env")
    return key


class HighlightlyClient:
    """GET con cache su disco, budget per esecuzione e limite giornaliero letto dagli header.
    La chiave va solo nell'header della richiesta: mai in log, errori o cache."""

    def __init__(
        self, key: str, cache_dir: Path, *, budget: int | None = None, min_interval: float = 1.0
    ) -> None:
        self._key, self.cache_dir, self.budget, self.min_interval = (
            key,
            cache_dir,
            budget,
            min_interval,
        )
        self.used = 0
        self.remaining_today: int | None = None
        self._last = 0.0

    def get(
        self, endpoint: str, params: dict[str, Any] | None = None, ttl: timedelta | None = None
    ) -> Any:
        """ttl=None: la risposta in cache non scade (partite concluse)."""
        query = urllib.parse.urlencode(sorted((params or {}).items()))
        digest = hashlib.sha1(query.encode()).hexdigest()[:16]
        path = self.cache_dir / endpoint.strip("/").replace("/", "_") / f"{digest}.json"
        if path.exists():
            cached = json.loads(path.read_text())
            age = datetime.now(UTC) - datetime.fromisoformat(cached["fetched_at"])
            if ttl is None or age < ttl:
                return cached["body"]
        body = self._fetch(endpoint, query)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"fetched_at": datetime.now(UTC).isoformat(), "body": body}))
        return body

    def _fetch(self, endpoint: str, query: str) -> Any:
        url = f"{BASE_URL}/{endpoint.strip('/')}" + (f"?{query}" if query else "")
        for attempt in range(4):
            if self.budget is not None and self.used >= self.budget:
                raise BudgetExhausted(f"budget di {self.budget} richieste esaurito")
            if self.remaining_today == 0:
                raise BudgetExhausted("limite giornaliero di Highlightly raggiunto")
            time.sleep(max(0.0, self.min_interval - (time.monotonic() - self._last)))
            self._last = time.monotonic()
            self.used += 1
            req = urllib.request.Request(url, headers={"x-rapidapi-key": self._key})
            try:
                with urllib.request.urlopen(req, timeout=30) as resp:
                    left = resp.headers.get("x-ratelimit-requests-remaining")
                    if left is not None and left.isdigit():
                        self.remaining_today = int(left)
                    return json.loads(resp.read())
            except urllib.error.HTTPError as exc:
                if exc.code == 429:
                    self.remaining_today = 0
                    raise BudgetExhausted("Highlightly: HTTP 429, limite raggiunto") from None
                if exc.code < 500:
                    raise HighlightlyError(f"{endpoint}: HTTP {exc.code}") from None
                log.warning("%s: HTTP %s, nuovo tentativo", endpoint, exc.code)
            # connessione chiusa o interrotta dal server: si riprova come per gli errori di rete
            except (
                urllib.error.URLError,
                TimeoutError,
                ConnectionError,
                http.client.HTTPException,
            ) as exc:
                log.warning("%s: errore di rete (%s), nuovo tentativo", endpoint, exc)
            time.sleep(5.0 * 2**attempt)
        raise HighlightlyError(f"{endpoint}: troppi tentativi falliti")


@dataclass(frozen=True)
class HlTarget:
    league_id: int
    season: int  # anno di inizio, come in Highlightly


def _first(body: Any) -> dict[str, Any]:
    """docs.json descrive un oggetto, ma l'API risponde con una lista da un elemento."""
    if isinstance(body, list):
        return body[0] if body else {}
    return body or {}


def _dmy(raw: str | None) -> date | None:
    """Date del profilo: GG/MM/AAAA."""
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", (raw or "").strip())
    return date(int(m[3]), int(m[2]), int(m[1])) if m else None


def _mdy(raw: str | None) -> date | None:
    """Date dei trasferimenti: "Sep 1, 2026"."""
    try:
        return datetime.strptime((raw or "").strip(), "%b %d, %Y").date()
    except ValueError:
        return None


def _height_cm(raw: str | None) -> int | None:
    """ "1,85 m" -> 185."""
    m = re.match(r"\s*(\d)[,.](\d{2})", raw or "")
    return int(m[1]) * 100 + int(m[2]) if m else None


def _transfer_type(raw: str | None) -> str:
    t = (raw or "").lower()
    if "end" in t and "loan" in t:
        return "end_of_loan"
    if "loan" in t:
        return "loan"
    if "free" in t:
        return "free"
    return "transfer" if "transfer" in t else "unknown"


def _num(v: Any) -> float:
    return float(v) if isinstance(v, int | float) else 0.0


def _match_stats(st: dict[str, Any]) -> dict[str, float]:
    """Statistiche di una partita nelle chiavi usate dal motore (come API-Football)."""
    out = {
        "goals": _num(st.get("goalsScored")),
        "assists": _num(st.get("assists")),
        "yellow_cards": _num(st.get("cardsYellow")),
        # shortcut: docs.json non dice se cardsRed include il secondo giallo; si usa solo cardsRed
        "red_cards": _num(st.get("cardsRed")),
        "shots_on_target": _num(st.get("shotsOnTarget")),
        "key_passes": _num(st.get("passesKey")),
        "passes": _num(st.get("passesTotal")),
        "passes_completed": _num(st.get("passesSuccessful")),
        "tackles_interceptions": _num(st.get("tacklesTotal")) + _num(st.get("interceptionsTotal")),
        "duels": _num(st.get("duelsTotal")),
        "duels_won": _num(st.get("duelsWon")),
        "dribbles_won": _num(st.get("dribblesSuccessful")),
        "saves": _num(st.get("goalsSaved")),
    }
    if isinstance(st.get("expectedGoalsPrevented"), int | float):
        out["goals_prevented"] = float(st["expectedGoalsPrevented"])
    return out


class HighlightlyProvider(DataProvider):
    source = "highlightly"
    description = "Highlightly Football API (stagione corrente, Serie A e B)"
    license_note = (
        "Condizioni d'uso non incluse nella documentazione tecnica (docs.json): verificarle "
        "sul sito di Highlightly prima di mostrare i dati a terzi"
    )
    match_existing = True

    def __init__(
        self, client: HighlightlyClient, targets: list[HlTarget], today: date | None = None
    ) -> None:
        self.client = client
        self.targets = targets
        self.today = today or date.today()

    def bundles(self) -> Iterator[SeasonBundle]:
        leagues = self.client.get(
            "leagues", {"countryCode": "IT", "limit": 100}, ttl=timedelta(days=7)
        )
        names = {lg["id"]: lg["name"] for lg in leagues.get("data", [])}
        for t in self.targets:
            name = names.get(t.league_id)
            if name not in COMPETITIONS:
                raise ValueError(f"campionato Highlightly {t.league_id} ({name}) non previsto")
            yield self._bundle(t, *COMPETITIONS[name])

    def _bundle(self, t: HlTarget, name: str, level: int) -> SeasonBundle:
        start, end = date(t.season, 7, 1), date(t.season + 1, 6, 30)
        live = end >= self.today  # stagione in corso: calendario e risultati cambiano
        matches = self._matches(t, timedelta(hours=12) if live else None)
        b = SeasonBundle(
            CompetitionRec(f"hl-{t.league_id}", name, "IT", level, None),
            SeasonRec(f"{t.season}-{(t.season + 1) % 100:02d}", start, end),
            frozenset(),
        )
        teams: dict[str, TeamRec] = {}
        agg: dict[tuple[str, str], dict[str, Any]] = {}
        positions: dict[str, str] = {}
        for mt in matches:
            for side in ("homeTeam", "awayTeam"):
                tm = mt[side]
                teams[str(tm["id"])] = TeamRec(str(tm["id"]), tm["name"], "IT")
            score = re.fullmatch(
                r"\s*(\d+)\s*-\s*(\d+)\s*", (mt["state"].get("score") or {}).get("current") or ""
            )
            done = mt["state"].get("description") in FINISHED and score is not None
            rnd = re.search(r"(\d+)$", mt.get("round") or "")
            b.matches.append(
                MatchRec(
                    str(mt["id"]),
                    int(rnd.group(1)) if rnd else None,
                    datetime.fromisoformat(mt["date"].replace("Z", "+00:00")),
                    str(mt["homeTeam"]["id"]),
                    str(mt["awayTeam"]["id"]),
                    int(score[1]) if done and score else None,
                    int(score[2]) if done and score else None,
                )
            )
            if done:
                self._add_box_score(mt["id"], agg, positions)
        players = [self._player(pid, positions[pid]) for pid in sorted({k[0] for k in agg})]
        b.players = [p for p, _ in players]
        b.transfers = [tr for _, trs in players for tr in trs]
        b.teams = list(teams.values())
        b.stats = [
            PlayerSeasonStatRec(pid, team, a["minutes"], a["apps"], a["starts"], a["stats"])
            for (pid, team), a in agg.items()
        ]
        types = {"results"} if any(x.home_goals is not None for x in b.matches) else set()
        if b.stats:
            types |= {"player_stats_basic", "player_stats_advanced"}
        b.data_types = frozenset(types)
        return b

    def _matches(self, t: HlTarget, ttl: timedelta | None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        offset = 0
        while True:
            params = {"leagueId": t.league_id, "season": t.season, "limit": 100, "offset": offset}
            body = self.client.get("matches", params, ttl=ttl)
            out += body.get("data", [])
            offset += 100
            if offset >= (body.get("pagination") or {}).get("totalCount", 0):
                return out

    def _add_box_score(
        self, match_id: int, agg: dict[tuple[str, str], dict[str, Any]], positions: dict[str, str]
    ) -> None:
        box = self.client.get(f"box-score/{match_id}")
        for side in box if isinstance(box, list) else [box]:
            team = str((side.get("team") or {}).get("id"))
            for p in side.get("players", []):
                minutes = p.get("minutesPlayed") or 0
                if not minutes:
                    continue  # in panchina e mai entrato
                pid = str(p["id"])
                positions.setdefault(pid, MACRO.get(p.get("position") or "", "MF"))
                a = agg.setdefault((pid, team), {"minutes": 0, "apps": 0, "starts": 0, "stats": {}})
                a["minutes"] += int(minutes)
                a["apps"] += 1
                a["starts"] += not p.get("isSubstitute")
                st = p.get("statistics")
                st = (st[0] if st else {}) if isinstance(st, list) else (st or {})
                for k, v in _match_stats(st).items():
                    a["stats"][k] = a["stats"].get(k, 0.0) + v

    def _player(self, pid: str, macro: str) -> tuple[PlayerRec, list[TransferRec]]:
        prof = _first(self.client.get(f"players/{pid}", ttl=timedelta(days=90)))
        p = prof.get("profile") or {}
        full = (p.get("fullName") or prof.get("fullName") or prof.get("name") or "").split(" ", 1)
        first, last = (full[0], full[1]) if len(full) == 2 else ("", full[0])
        pos = (p.get("position") or {}).get("main")
        secondary = (p.get("position") or {}).get("secondary") or ""
        player = PlayerRec(
            pid,
            first,
            last,
            _dmy(p.get("birthDate")),
            (),  # cittadinanza in testo libero: nessun codice ISO affidabile
            p.get("foot") or None,
            _height_cm(p.get("height")),
            SPECIFIC.get(pos or "", macro),
            tuple(
                sorted({SPECIFIC[s.strip()] for s in secondary.split(",") if s.strip() in SPECIFIC})
            ),
        )
        transfers = [
            TransferRec(pid, on, _transfer_type(tr.get("type")), tr.get("from") or "", tr["to"])
            for tr in prof.get("transfers") or []
            if (on := _mdy(tr.get("transferDate"))) is not None and tr.get("to")
        ]
        return player, transfers
