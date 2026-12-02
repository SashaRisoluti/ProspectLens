"""Riga di comando: `prospectlens <comando>`."""

import argparse
import getpass
import json
import logging
import os
import re
import time
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from prospectlens.config import SportConfig, load_sport
from prospectlens.db.session import new_session
from prospectlens.pipeline.backtest import run_backtest, write_report
from prospectlens.pipeline.compute import compute
from prospectlens.pipeline.importer import import_provider
from prospectlens.pipeline.sync_config import sync_config
from prospectlens.providers.api_football import ApiFootballProvider, LeagueSeason
from prospectlens.providers.api_football_client import (
    ApiFootballClient,
    ApiFootballError,
    BudgetExhausted,
    api_key_from_env,
)
from prospectlens.providers.base import CompetitionRec, DataProvider, SeasonRec
from prospectlens.providers.csv_import import CsvImportProvider, load_mapping
from prospectlens.providers.highlightly import (
    HighlightlyClient,
    HighlightlyError,
    HighlightlyProvider,
    HlTarget,
)
from prospectlens.providers.highlightly import api_key_from_env as hl_key_from_env
from prospectlens.providers.mock import SCALES, MockProvider
from prospectlens.settings import get_settings

log = logging.getLogger("prospectlens")


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(prog="prospectlens")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sync-config", help="copia metriche e lenti dal YAML al database")
    sub.add_parser("compute", help="calcola metriche, Indice talento e lenti")
    worker = sub.add_parser("worker", help="esegue `compute` ogni giorno all'ora indicata")
    worker.add_argument("--hour", type=int, default=int(os.environ.get("PIPELINE_HOUR", 5)))
    seed = sub.add_parser("seed", help="genera e importa i dati mock")
    seed.add_argument("--scale", choices=sorted(SCALES), default="demo")
    seed.add_argument("--seed", type=int, default=42)
    api = sub.add_parser("import-api", help="importa da API-Football (consuma richieste)")
    api.add_argument(
        "--league",
        type=int,
        required=True,
        action="append",
        help="ID API della competizione (vedi docs/data-coverage.md)",
    )
    api.add_argument("--season", type=int, required=True, help="anno di inizio, es. 2024")
    api.add_argument("--budget", type=int, default=None, help="richieste reali massime")
    api.add_argument(
        "--with-match-details",
        action="store_true",
        help="formazioni ed eventi: una richiesta per partita (serve per la lente B)",
    )
    csv_ = sub.add_parser("import-csv", help="importa un file CSV di statistiche stagionali")
    csv_.add_argument("file", type=Path)
    csv_.add_argument("--mapping", default="wyscout", help="nome del file in config/csv")
    csv_.add_argument("--competition", required=True, help='es. "Serie D"')
    csv_.add_argument("--level", type=int, required=True, help="livello nella piramide")
    csv_.add_argument("--group", default=None, help="girone, es. A")
    csv_.add_argument("--season", required=True, help="es. 2024-25")
    plan = sub.add_parser(
        "import-plan", help="esegue il piano di import API (API_IMPORT_PLAN), poi calcola"
    )
    plan.add_argument("--plan", default=os.environ.get("API_IMPORT_PLAN", ""))
    plan.add_argument("--budget", type=int, default=int(os.environ.get("API_DAILY_BUDGET", 95)))
    user = sub.add_parser(
        "create-user",
        help="crea un utente e, se manca, il club (password: PROSPECTLENS_PASSWORD o prompt)",
    )
    user.add_argument("--org", required=True, help='nome del club, es. "US Esempio"')
    user.add_argument("--email", required=True)
    user.add_argument("--name", required=True, help="nome e cognome")
    user.add_argument(
        "--role", choices=["platform_admin", "org_admin", "scout"], default="org_admin"
    )
    sub.add_parser("openapi", help="stampa lo schema OpenAPI dell'API (contratto col frontend)")
    bt = sub.add_parser(
        "backtest", help="validazione temporale di lenti e modelli, scrive il report"
    )
    bt.add_argument("--out", type=Path, default=Path("docs/model-report.md"))
    bt.add_argument("--dataset", default="dati reali", help="descrizione dei dati nel report")
    args = parser.parse_args(argv)
    if args.cmd == "openapi":
        from prospectlens.api.main import app

        print(json.dumps(app.openapi(), indent=2, ensure_ascii=False, sort_keys=True))
        return
    if args.cmd == "create-user":
        _create_user(args.org, args.email, args.name, args.role)
        return

    settings = get_settings()
    cfg = load_sport(settings.config_dir)
    provider: DataProvider | None = None
    if args.cmd == "seed":
        provider = MockProvider(cfg, args.scale, args.seed)
    elif args.cmd == "import-api":
        client = ApiFootballClient(
            api_key_from_env(), settings.cache_dir / "api-football", budget=args.budget
        )
        targets = [LeagueSeason(lg, args.season) for lg in args.league]
        provider = ApiFootballProvider(client, targets, args.with_match_details)
    elif args.cmd == "import-csv":
        year = int(args.season[:4])
        group = args.group.upper() if args.group else None
        comp = CompetitionRec(
            f"{args.competition}-{group or ''}".lower().replace(" ", "-"),
            args.competition,
            "IT",
            args.level,
            group,
        )
        season = SeasonRec(
            f"{year}-{(year + 1) % 100:02d}", date(year, 7, 1), date(year + 1, 6, 30)
        )
        mapping = load_mapping(settings.config_dir / "csv" / f"{args.mapping}.yaml")
        provider = CsvImportProvider(args.file, mapping, comp, season)
    with new_session() as session:
        sport_id = sync_config(session, cfg)
        log.info(
            "configurazione sincronizzata: %d metriche, %d lenti", len(cfg.metrics), len(cfg.goals)
        )
        if provider is not None:
            t = time.monotonic()
            try:
                report = import_provider(session, provider, sport_id)
            except BudgetExhausted as exc:
                session.rollback()
                log.warning(
                    "import interrotto (%s): le competizioni complete sono salvate, "
                    "rilancia lo stesso comando per riprendere dalla cache",
                    exc,
                )
                return
            log.info(
                "import %s in %.0f s: %d bundle, %s",
                provider.source,
                time.monotonic() - t,
                report.bundles,
                report.counts,
            )
        if args.cmd == "backtest":
            write_report(run_backtest(session, sport_id, cfg), args.out, args.dataset)
            log.info("report scritto in %s", args.out)
        if args.cmd == "import-plan":
            _import_plan(session, sport_id, args.plan, args.budget)
            hl_plan = os.environ.get("HIGHLIGHTLY_IMPORT_PLAN", "")
            if hl_plan.strip("'\" ") and os.environ.get("API_HIGHLIGHTLY_KEY"):
                budget = int(os.environ.get("HIGHLIGHTLY_DAILY_BUDGET", 95))
                _import_highlightly(session, sport_id, hl_plan, budget)
        if args.cmd in ("seed", "compute", "import-api", "import-csv", "import-plan"):
            _compute(session, sport_id, cfg)
        if args.cmd == "worker":
            _worker(args.hour, sport_id, cfg)


def _create_user(org_name: str, email: str, full_name: str, role: str) -> None:
    from prospectlens.api.auth import hash_password
    from prospectlens.db import models as m

    password = os.environ.get("PROSPECTLENS_PASSWORD") or getpass.getpass("Password: ")
    if len(password) < 12:
        raise SystemExit("La password deve avere almeno 12 caratteri.")
    slug = re.sub(r"[^a-z0-9]+", "-", org_name.lower()).strip("-")
    with new_session() as session:
        org = session.scalar(select(m.Organization).where(m.Organization.slug == slug))
        if org is None:
            org = m.Organization(name=org_name, slug=slug)
            session.add(org)
            session.flush()
        if session.scalar(select(m.AppUser.id).where(m.AppUser.email == email.lower())):
            raise SystemExit(f"Esiste già un utente {email}.")
        session.add(
            m.AppUser(
                organization_id=org.id,
                email=email.lower(),
                full_name=full_name,
                password_hash=hash_password(password),
                role=role,
            )
        )
        session.commit()
    log.info("utente %s (%s) creato nel club %s", email, role, org_name)


EXTRAS = {"details", "transfers"}


def parse_plan(text: str, allowed: set[str] = EXTRAS) -> list[tuple[list[int], int, set[str]]]:
    """'138:2024; 136:2024:details:transfers' -> [([138], 2024, set()), ([136], 2024, {...})].
    `:details` scarica formazioni ed eventi (una richiesta per partita), `:transfers`
    trasferimenti e prestiti (una richiesta per squadra)."""
    plan = []
    for item in text.strip().strip("'\"").replace("\n", ";").split(";"):
        if item.strip():
            leagues, season, *extra = item.strip().split(":")
            if not set(extra) <= allowed:
                raise ValueError(f"voce del piano non valida: {item!r}")
            plan.append(([int(x) for x in leagues.split(",")], int(season), set(extra)))
    return plan


def _run_plan(
    session: Session,
    sport_id: int,
    plan: list[tuple[list[int], int, set[str]]],
    make: Callable[[list[int], int, set[str]], DataProvider],
) -> None:
    """Importa le voci del piano in ordine finché c'è budget. Le voci già importate si
    rileggono dalla cache senza consumare richieste: il piano si completa in più giorni.
    Una voce non accessibile (es. stagione fuori dal piano del fornitore) si salta: le altre
    proseguono e il calcolo del giorno non si blocca."""
    for leagues, season, extras in plan:
        try:
            report = import_provider(session, make(leagues, season, extras), sport_id)
        except BudgetExhausted as exc:
            session.rollback()
            log.warning(
                "piano interrotto a %s:%s (%s): riprende al prossimo giro", leagues, season, exc
            )
            break
        except (ApiFootballError, HighlightlyError, RuntimeError, ValueError) as exc:
            session.rollback()
            log.warning("voce %s:%s saltata: %s", leagues, season, exc)
            continue
        log.info("importato %s:%s %s", leagues, season, report.counts)


def _import_plan(session: Session, sport_id: int, plan_text: str, budget: int) -> None:
    plan = parse_plan(plan_text)
    if not plan:
        log.info("nessun piano di import (API_IMPORT_PLAN vuoto)")
        return
    client = ApiFootballClient(
        api_key_from_env(), get_settings().cache_dir / "api-football", budget=budget
    )
    _run_plan(
        session,
        sport_id,
        plan,
        lambda leagues, season, extras: ApiFootballProvider(
            client,
            [LeagueSeason(lg, season) for lg in leagues],
            match_details="details" in extras,
            transfers="transfers" in extras,
        ),
    )
    log.info("richieste reali usate (API-Football): %d", client.used)


def _import_highlightly(session: Session, sport_id: int, plan_text: str, budget: int) -> None:
    """Stagione corrente di Serie A e B da Highlightly (HIGHLIGHTLY_IMPORT_PLAN)."""
    plan = parse_plan(plan_text, allowed=set())
    client = HighlightlyClient(
        hl_key_from_env(), get_settings().cache_dir / "highlightly", budget=budget
    )
    _run_plan(
        session,
        sport_id,
        plan,
        lambda leagues, season, _: HighlightlyProvider(
            client, [HlTarget(lg, season) for lg in leagues]
        ),
    )
    log.info("richieste reali usate (Highlightly): %d", client.used)


def _compute(session: Session, sport_id: int, cfg: SportConfig) -> None:
    t = time.monotonic()
    result = compute(session, sport_id, cfg)
    log.info("calcolo completato in %.0f s: %s", time.monotonic() - t, result)


def _worker(hour: int, sport_id: int, cfg: SportConfig) -> None:
    """Ciclo minimo: esegue subito il piano di import (se configurato) e il calcolo, poi
    ogni giorno all'ora indicata (UTC). L'esecuzione all'avvio recupera i giorni persi se
    la macchina era spenta; dopo uno standby il giro parte entro un minuto dal risveglio."""
    while True:
        try:
            with new_session() as session:
                if os.environ.get("API_IMPORT_PLAN") and os.environ.get("API_FOOTBALL_KEY"):
                    _import_plan(
                        session,
                        sport_id,
                        os.environ["API_IMPORT_PLAN"],
                        int(os.environ.get("API_DAILY_BUDGET", 95)),
                    )
                hl_plan = os.environ.get("HIGHLIGHTLY_IMPORT_PLAN", "")
                if hl_plan.strip("'\" ") and os.environ.get("API_HIGHLIGHTLY_KEY"):
                    _import_highlightly(
                        session,
                        sport_id,
                        hl_plan,
                        int(os.environ.get("HIGHLIGHTLY_DAILY_BUDGET", 95)),
                    )
                _compute(session, sport_id, cfg)
        except Exception:
            log.exception("import o calcolo fallito, riprovo al prossimo giro")
        now = datetime.now(UTC)
        run_at = now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if run_at <= now:
            run_at += timedelta(days=1)
        log.info("prossimo giro: %s", run_at.isoformat())
        while datetime.now(UTC) < run_at:  # a passi brevi: lo sleep non conta lo standby
            time.sleep(60)


if __name__ == "__main__":
    main()
