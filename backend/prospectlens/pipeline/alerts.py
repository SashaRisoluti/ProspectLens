"""Avvisi sulle ricerche salvate: dopo ogni calcolo, i giocatori che entrano tra i primi
`TOP_N` risultati di una ricerca salvata (ordinata per il punteggio della lente) e non c'erano
prima. Alla prima esecuzione di una ricerca gli avvisi nascono già letti: servono da base di
partenza, non da notifica.

Un giocatore che esce e poi rientra non genera un secondo avviso (un avviso per ricerca,
giocatore e stagione).
"""

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from prospectlens.config import SportConfig
from prospectlens.db import models as m
from prospectlens.search import SearchError, SearchParams, run_search

TOP_N = 50


def saved_params(ss: m.SavedSearch) -> SearchParams:
    """Parametri completi di una ricerca salvata (lente, pesi e filtri)."""
    return SearchParams.model_validate({**ss.filters, **ss.weights, "goal": ss.goal_code})


def refresh_alerts(session: Session, cfg: SportConfig, ss: m.SavedSearch) -> int:
    """Esegue la ricerca e registra i nuovi ingressi. Restituisce gli avvisi non letti creati."""
    p = saved_params(ss).model_copy(
        update={"sort": "score", "order": "desc", "page": 1, "page_size": TOP_N}
    )
    try:
        _, rows, _, _ = run_search(session, cfg, p)
    except SearchError:  # ricerca non più valida (es. pesi cambiati): nessun avviso
        return 0
    now = datetime.now(UTC)
    baseline = ss.last_run_at is None
    ids = [(r.player_id, r.season_id) for r in rows if r._score is not None]
    created = 0
    if ids:
        stmt = pg_insert(m.Alert).values(
            [
                {
                    "organization_id": ss.organization_id,
                    "saved_search_id": ss.id,
                    "player_id": pid,
                    "season_id": sid,
                    "read_at": now if baseline else None,
                }
                for pid, sid in ids
            ]
        )
        res = session.execute(
            stmt.on_conflict_do_nothing(
                index_elements=["saved_search_id", "player_id", "season_id"]
            ).returning(m.Alert.id)
        )
        created = 0 if baseline else len(res.all())
    ss.last_run_at = now
    return created


def generate_alerts(session: Session, cfg: SportConfig) -> int:
    """Tutte le ricerche salvate di tutti i club, dopo l'aggiornamento della vista."""
    total = sum(refresh_alerts(session, cfg, ss) for ss in session.scalars(select(m.SavedSearch)))
    session.commit()
    return total
