"""Passo 0 per Highlightly: verifica a campione cosa offre davvero il piano gratuito.

Uso:  make highlightly-check
      --discover   solo elenco dei campionati italiani (1 richiesta), per controllare i nomi
      --budget N   richieste reali massime per questa esecuzione (default 70)
      --refresh    ignora la cache

Endpoint e parametri vengono da docs.json (documentazione OpenAPI di Highlightly). Gli ID
delle competizioni non sono scritti nel codice: si cercano per nome con /leagues?countryCode=IT.
La chiave arriva solo da API_HIGHLIGHTLY_KEY. Le risposte sono in cache (data/cache/highlightly,
fuori da git): se il budget finisce, la prossima esecuzione riprende da dove si era fermata.
Scrive docs/highlightly-coverage.md con soli valori aggregati, nessun nome di giocatore.
"""

import argparse
import hashlib
import json
import logging
import os
import re
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "cache" / "highlightly"
REPORT = ROOT / "docs" / "highlightly-coverage.md"
BASE_URL = "https://soccer.highlightly.net"
PLAYER_SAMPLE = 8  # giocatori di Serie C cercati per nome
SEASONS = (2022, 2023, 2024)  # le stagioni che importiamo da API-Football
log = logging.getLogger("highlightly")

# Nome normalizzato del campionato -> etichetta. Le corrispondenze trovate si stampano.
TARGETS = [
    (r"^serie a$", "Serie A"),
    (r"^serie b$", "Serie B"),
    (r"^serie c", "Serie C"),
    (r"primavera", "Primavera"),
]
# Statistiche per giocatore che nel nostro progetto contano come "avanzate" (docs.json,
# PlayerBoxScoreStatisticsDto).
ADVANCED = ("shotsTotal", "passesKey", "tacklesTotal", "duelsTotal", "dribblesTotal")


class HighlightlyError(RuntimeError):
    pass


class BudgetExhausted(HighlightlyError):
    pass


def api_key_from_env() -> str:
    key = os.environ.get("API_HIGHLIGHTLY_KEY", "").strip().strip("'\"")
    if not key:
        raise HighlightlyError("API_HIGHLIGHTLY_KEY non impostata in .env")
    return key


class Client:
    """GET con cache su disco, budget per esecuzione e attesa tra le richieste."""

    def __init__(self, key: str, budget: int, refresh: bool, min_interval: float = 1.0) -> None:
        self._key, self.budget, self.refresh = key, budget, refresh
        self.min_interval, self.used = min_interval, 0
        self.remaining_today: int | None = None
        self._last = 0.0

    def get(self, endpoint: str, params: dict[str, Any] | None = None) -> Any:
        params = params or {}
        query = urllib.parse.urlencode(sorted(params.items()))
        path = (
            CACHE
            / endpoint.strip("/").replace("/", "_")
            / (hashlib.sha1(query.encode()).hexdigest()[:16] + ".json")
        )
        if path.exists() and not self.refresh:
            return json.loads(path.read_text())["body"]
        body = self._fetch(endpoint, query)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"fetched_at": datetime.now(UTC).isoformat(), "body": body}))
        return body

    def _fetch(self, endpoint: str, query: str) -> Any:
        url = f"{BASE_URL}/{endpoint.strip('/')}" + (f"?{query}" if query else "")
        for attempt in range(4):
            if self.used >= self.budget:
                raise BudgetExhausted(f"budget di {self.budget} richieste esaurito")
            if self.remaining_today == 0:
                raise BudgetExhausted("limite giornaliero del fornitore raggiunto")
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
                    log.warning("%s: HTTP 429, attendo", endpoint)
                    self.remaining_today = 0 if attempt == 3 else self.remaining_today
                elif exc.code >= 500:
                    log.warning("%s: HTTP %s, nuovo tentativo", endpoint, exc.code)
                else:  # 4xx: errore nostro o di piano, inutile ripetere (la chiave non si stampa)
                    raise HighlightlyError(f"{endpoint}: HTTP {exc.code}") from None
            except (urllib.error.URLError, TimeoutError) as exc:
                log.warning("%s: errore di rete (%s), nuovo tentativo", endpoint, exc)
            time.sleep(5.0 * 2**attempt)
        raise HighlightlyError(f"{endpoint}: troppi tentativi falliti")


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def name_key(full_name: str, birth: str | None) -> tuple[str, str] | None:
    """Chiave di abbinamento con i giocatori di API-Football: nome (parole in ordine
    alfabetico, così "Rossi Mario" = "Mario Rossi") e data di nascita."""
    if not birth:
        return None
    return " ".join(sorted(norm(full_name).split())), birth[:10]


def discover(c: Client) -> tuple[list[dict[str, Any]], str | None]:
    leagues: list[dict[str, Any]] = []
    plan = None
    offset = 0
    while True:
        body = c.get("leagues", {"countryCode": "IT", "limit": 100, "offset": offset})
        leagues += body["data"]
        plan = plan or (body.get("plan") or {}).get("message")
        offset += 100
        if offset >= body["pagination"]["totalCount"]:
            return leagues, plan


def pick_targets(leagues: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {label: [] for _, label in TARGETS}
    for lg in leagues:
        for pattern, label in TARGETS:
            if re.search(pattern, norm(lg["name"])):
                out[label].append(lg)
                break
    return out


def finished_matches(body: dict[str, Any]) -> list[dict[str, Any]]:
    return [m for m in body["data"] if (m.get("state") or {}).get("description") == "Finished"]


def first(body: Any) -> dict[str, Any]:
    return (body[0] if body else {}) if isinstance(body, list) else body


def box_stats(player: dict[str, Any]) -> dict[str, Any]:
    st = player.get("statistics")
    if isinstance(st, list):  # docs.json: array; si accetta anche un oggetto singolo
        st = st[0] if st else {}
    return st or {}


def run(c: Client, discover_only: bool) -> dict[str, Any]:
    leagues, plan = discover(c)
    result: dict[str, Any] = {
        "plan": plan,
        "italian_leagues": sorted(
            (
                {
                    "id": lg["id"],
                    "name": lg["name"],
                    "seasons": sorted(s["season"] for s in lg["seasons"]),
                }
                for lg in leagues
            ),
            key=lambda x: x["name"],
        ),
        "targets": {},
        "samples": {},
        "players": [],
    }
    targets = pick_targets(leagues)
    result["targets"] = {
        k: [{"id": lg["id"], "name": lg["name"]} for lg in v] for k, v in targets.items()
    }
    if discover_only:
        return result

    # 1. accesso alle partite per campionato e stagione
    access: list[dict[str, Any]] = []
    sample_matches: dict[str, list[dict[str, Any]]] = {}
    for label, lgs in targets.items():
        for lg in lgs:
            have = {s["season"] for s in lg["seasons"]}
            for season in SEASONS:
                row: dict[str, Any] = {"label": label, "league": lg["name"], "season": season}
                if season not in have:
                    access.append(row | {"listed": False})
                    continue
                body = c.get("matches", {"leagueId": lg["id"], "season": season, "limit": 100})
                fin = finished_matches(body)
                row |= {
                    "listed": True,
                    "total": body["pagination"]["totalCount"],
                    "finished_in_page": len(fin),
                    "plan_message": (body.get("plan") or {}).get("message"),
                }
                access.append(row)
                if season == 2024 and fin:
                    sample_matches.setdefault(label, []).extend(fin[:2])
    result["access"] = access

    # 2. per partita: formazioni e statistiche per giocatore
    for label, matches in sample_matches.items():
        players_total = with_minutes = adv_nonnull = adv_nonzero = 0
        xg = 0
        lineup_ok = 0
        ids: list[int] = []  # giocatori che hanno giocato, per il campione dei profili
        for m in matches:
            box = c.get(f"box-score/{m['id']}")
            for side in box if isinstance(box, list) else [box]:
                for p in side.get("players", []):
                    st = box_stats(p)
                    players_total += 1
                    if not p.get("minutesPlayed"):
                        continue  # in panchina e mai entrato: i suoi zeri non sono dati
                    with_minutes += 1
                    adv_nonnull += any(st.get(k) is not None for k in ADVANCED)
                    adv_nonzero += any((st.get(k) or 0) > 0 for k in ADVANCED)
                    xg += st.get("expectedGoals") is not None
                    if p["id"] not in ids:
                        ids.append(p["id"])
            lu = c.get(f"lineups/{m['id']}")
            lineup_ok += bool(lu.get("homeTeam", {}).get("initialLineup"))
        result["samples"][label] = {
            "matches": len(matches),
            "players": players_total,
            "with_minutes": with_minutes,
            "advanced_nonnull": adv_nonnull,
            "advanced_nonzero": adv_nonzero,
            "expected_goals": xg,
            "lineups_ok": lineup_ok,
        }
        result.setdefault("player_ids", {})[label] = ids

    # 3. partendo dai nostri giocatori di Serie C 2024-25: li si cerca per nome (/players non ha
    # altri filtri), poi profilo e statistiche. Misura abbinamento e copertura della Serie C.
    result["players"] = [sample_player(c, *t) for t in db_sample(PLAYER_SAMPLE)]
    result["profile_label"] = "Serie C 2024-25 (da API-Football)"
    return result


def parse_date(s: str | None) -> str | None:
    """Highlightly scrive le date GG/MM/AAAA."""
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", s or "")
    return f"{m[3]}-{m[2]}-{m[1]}" if m else None


def db_sample(n: int) -> list[tuple[str, str]]:
    """n giocatori di Serie C 2024-25 con più di 2000 minuti e data di nascita nota, dal
    database reale (sempre gli stessi: ordine per id). Vuoto se il database non risponde."""
    if not os.environ.get("DATABASE_URL"):
        return []
    from sqlalchemy import text

    from prospectlens.db.session import new_session

    q = text(
        """select p.first_name || ' ' || p.last_name, p.birth_date::text
           from player p join player_season_stats st on st.player_id = p.id
           join competition c on c.id = st.competition_id join season s on s.id = st.season_id
           where c.name = 'Serie C' and s.label = '2024-25' and st.minutes > 2000
             and p.birth_date is not null
           order by p.id limit :n"""
    )
    with new_session() as s:
        return [(r[0], r[1]) for r in s.execute(q, {"n": n})]


def sample_player(c: Client, full_name: str, birth: str) -> dict[str, Any]:
    found = c.get("players", {"name": full_name, "limit": 10})
    want = " ".join(sorted(norm(full_name).split()))
    ids = [
        x["id"]
        for x in (found if isinstance(found, list) else found.get("data", []))
        if " ".join(sorted(norm(x.get("fullName") or x.get("name", "")).split())) == want
    ]
    row: dict[str, Any] = {"found": bool(ids), "birth_ok": False}
    if not ids:
        return row
    prof = first(c.get(f"players/{ids[0]}"))
    stats = first(c.get(f"players/{ids[0]}/statistics"))
    p = prof.get("profile") or {}
    club = p.get("club") or {}
    rows = [r for r in stats.get("perCompetition", []) if r.get("season") == "24/25"]
    serie_c = [r for r in rows if norm(r.get("league", "")).startswith("serie c")]
    return row | {
        "profile_filled": bool(p),  # profilo con dati, non solo un identificativo
        "birth_ok": parse_date(p.get("birthDate")) == birth,
        "foot": bool(p.get("foot")),
        "height": bool(p.get("height")),
        "contract": bool(club.get("contractExpiry")),
        "market_values": len(prof.get("marketValue") or []),
        "injuries": len(prof.get("injuries") or []),
        "transfers": len(prof.get("transfers") or []),
        "serie_c_2425": bool(serie_c),
        "serie_c_minutes": any(r.get("minutesPlayed") for r in serie_c),
        "serie_c_conceded": any(r.get("goalsConceded") is not None for r in serie_c),
    }


# --------------------------------------------------------------------------- report


def pct(n: int, d: int) -> str:
    return "—" if d == 0 else f"{100 * n / d:.0f}% ({n}/{d})"


def write_report(r: dict[str, Any], used: int, remaining: int | None) -> None:
    L = [
        "# Verifica di Highlightly (passo 0)",
        "",
        f"Generato il {datetime.now(UTC):%Y-%m-%d %H:%M} UTC da `scripts/highlightly_check.py`. "
        f"Richieste reali usate: {used}"
        + (f"; rimaste oggi: {remaining}." if remaining is not None else "."),
        "Solo valori aggregati, nessun nome di giocatore. Endpoint e campi da `docs.json`.",
        "",
        f"Piano rilevato dalla risposta dell'API: {r['plan'] or 'nessun messaggio'}",
        "",
        "## Campionati italiani trovati e corrispondenza con le nostre competizioni",
        "",
        "| Nostra competizione | Campionati Highlightly (ID) |",
        "|---|---|",
    ]
    for label, lgs in r["targets"].items():
        L.append(
            f"| {label} | "
            + (", ".join(f"{x['name']} ({x['id']})" for x in lgs) or "**non trovata**")
            + " |"
        )
    L += [
        "",
        "Tutti i campionati italiani restituiti da `/leagues?countryCode=IT`:",
        "",
        "| ID | Nome | Stagioni |",
        "|---|---|---|",
    ]
    L += [
        f"| {x['id']} | {x['name']} | {', '.join(map(str, x['seasons']))} |"
        for x in r["italian_leagues"]
    ]
    if "access" in r:
        L += [
            "",
            "## Accesso alle partite 2022-2024 (una pagina da 100)",
            "",
            "| Campionato | Stagione | In elenco | Partite totali | Concluse (1a pagina) "
            "| Messaggio del piano |",
            "|---|---|---|---|---|---|",
        ]
        for a in r["access"]:
            L.append(
                f"| {a['league']} | {a['season']} | {'sì' if a['listed'] else 'no'} | "
                f"{a.get('total', '—')} | "
                f"{a.get('finished_in_page', '—')} | {a.get('plan_message') or ''} |"
            )
        L += [
            "",
            "## Statistiche per partita e giocatore, stagione 2024 (2 partite per campionato)",
            "",
            "| Campionato | In distinta | Hanno giocato | Avanzate presenti | "
            "Con almeno una avanzata > 0 | Con xG | Partite con formazione |",
            "|---|---|---|---|---|---|---|",
        ]
        for label, s in r["samples"].items():
            n, played = s["players"], s["with_minutes"]
            L.append(
                f"| {label} | {n} | {played} | {pct(s['advanced_nonnull'], played)} | "
                f"{pct(s['advanced_nonzero'], played)} | {pct(s['expected_goals'], played)} | "
                f"{s['lineups_ok']}/{s['matches']} |"
            )
        ps = r["players"]
        L += [
            "",
            f"## Giocatori di {r['profile_label']}: ricerca per nome (campione di {len(ps)})",
            "",
        ]
        found = [p for p in ps if p["found"]]
        if ps:
            L += [
                "| Dato | Giocatori |",
                "|---|---|",
                f"| Trovati per nome | {pct(len(found), len(ps))} |",
            ]
            rowspec = [
                ("Profilo con dati (non vuoto)", "profile_filled"),
                ("Data di nascita uguale a quella di API-Football", "birth_ok"),
                ("Piede", "foot"),
                ("Altezza", "height"),
                ("Scadenza contratto", "contract"),
                ("Statistiche Serie C 2024/25", "serie_c_2425"),
                ("Minuti in Serie C 2024/25", "serie_c_minutes"),
                ("Gol subiti presenti (per i portieri)", "serie_c_conceded"),
            ]
            L += [
                f"| {lb} | {pct(sum(bool(p.get(k)) for p in found), len(found))} |"
                for lb, k in rowspec
            ]
            L += [
                f"| {lb} | {pct(sum(p.get(k, 0) > 0 for p in found), len(found))} |"
                for lb, k in [
                    ("Valori di mercato (almeno 1)", "market_values"),
                    ("Infortuni (almeno 1)", "injuries"),
                    ("Trasferimenti (almeno 1)", "transfers"),
                ]
            ]
        else:
            L.append("Database non raggiungibile: campione non eseguito.")
    L += [
        "",
        "## Limiti di questa verifica",
        "",
        "- Campione piccolo: serve a decidere se andare avanti, non a misurare la copertura.",
        "- `docs.json` è la documentazione tecnica dell'API: **non contiene termini d'uso né "
        "licenza**. La licenza sul riuso dei dati va letta sul sito di Highlightly prima di "
        "mostrare i dati a terzi.",
        "",
    ]
    REPORT.write_text("\n".join(L), encoding="utf-8")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--budget", type=int, default=70)
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--discover", action="store_true")
    args = ap.parse_args()
    client = Client(api_key_from_env(), args.budget, args.refresh)
    try:
        result = run(client, args.discover)
    except BudgetExhausted as exc:
        log.warning("%s: rilancia per proseguire, le risposte già ottenute sono in cache", exc)
        return
    write_report(result, client.used, client.remaining_today)
    log.info("report scritto in %s (richieste usate: %d)", REPORT, client.used)
    counts = Counter({k: len(v) for k, v in result["targets"].items()})
    log.info("campionati trovati: %s", dict(counts))


if __name__ == "__main__":
    main()
