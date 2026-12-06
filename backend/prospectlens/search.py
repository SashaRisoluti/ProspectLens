"""Ricerca sulla vista `player_search`: parametri, filtri, punteggio della lente.

Usata dall'API (/api/search) e dal generatore di avvisi, così una ricerca salvata dà gli
stessi risultati della ricerca fatta a mano.
"""

from typing import Any, Literal

from pydantic import BaseModel, Field
from sqlalchemy import (
    ColumnElement,
    Integer,
    and_,
    column,
    func,
    literal,
    select,
    table,
    true,
)
from sqlalchemy.engine import Row
from sqlalchemy.orm import Session

from prospectlens.config import SportConfig

LENSES = ("growth", "impact", "longevity", "jump")
_COLS = [
    "player_id",
    "season_id",
    "season_label",
    "season_start",
    "first_name",
    "last_name",
    "birth_date",
    "nationalities",
    "foot",
    "height_cm",
    "position",
    "macro",
    "age",
    "is_eu",
    "competition_id",
    "competition_name",
    "group_code",
    "competition_level",
    "team_id",
    "team_name",
    "minutes",
    "level",
    "talent_index",
    "promotion_prob",
    "reliability",
    "level_pct",
    "minutes_share",
    "seasons_observed",
    "search_name",
]
_LENS_COLS = [
    f"{g}_{c}" for g in LENSES for c in ("status", "score", "ci_low", "ci_high", "reliability")
]
ps = table("player_search", *[column(c) for c in _COLS + _LENS_COLS])
RANK = {"low": 0, "medium": 1, "high": 2}


class SearchError(ValueError):
    """Parametri di ricerca non validi (l'API li restituisce come 422)."""


class SearchParams(BaseModel):
    goal: Literal["growth", "impact", "longevity", "jump", "custom"] = "growth"
    w_growth: int = Field(0, ge=0, le=100)
    w_impact: int = Field(0, ge=0, le=100)
    w_longevity: int = Field(0, ge=0, le=100)
    season: str | None = Field(None, description="es. 2024-25; vuoto = l'ultima")
    macro: list[str] = []
    position: list[str] = []
    age_min: float | None = Field(None, ge=0)
    age_max: float | None = Field(None, ge=0, description="vuoto = tetto della lente")
    competition_id: list[int] = []
    competition_level: list[int] = []
    min_minutes: int = Field(0, ge=0)
    min_reliability: Literal["low", "medium", "high"] = "low"
    eu: bool | None = None
    nationality: str | None = None
    q: str | None = Field(None, max_length=64)
    sort: str = "score"
    order: Literal["asc", "desc"] = "desc"
    page: int = Field(1, ge=1)
    page_size: int = Field(25, ge=1, le=100)


def _custom_score(weights: dict[str, int]) -> ColumnElement[Any]:
    """Media pesata delle lenti disponibili: una lente senza punteggio non conta come 0,
    il suo peso si ridistribuisce sulle altre."""
    num = sum(
        (literal(w) * func.coalesce(ps.c[f"{g}_score"], 0) for g, w in weights.items() if w),
        literal(0.0),
    )
    den = sum(
        (
            literal(w) * (ps.c[f"{g}_score"].is_not(None)).cast(Integer)
            for g, w in weights.items()
            if w
        ),
        literal(0),
    )
    return num / func.nullif(den, 0)


SORTS = {"score", "level", "talent_index", "promotion", "age", "minutes", "name"}


def run_search(
    db: Session, cfg: SportConfig, p: SearchParams
) -> tuple[int, list[Row[Any]], str | None, dict[str, int] | None]:
    """Restituisce (totale, righe con colonna `_score`, stagione usata, pesi)."""
    if p.sort not in SORTS:
        raise SearchError(f"Ordinamento non valido: {p.sort}")
    weights = None
    if p.goal == "custom":
        weights = {"growth": p.w_growth, "impact": p.w_impact, "longevity": p.w_longevity}
        if sum(weights.values()) != 100:
            raise SearchError("Nella lente personalizzata i pesi sommano 100.")
        score = _custom_score(weights)
        rel_col = ps.c.reliability  # la personalizzata filtra sull'affidabilità del Livello
    else:
        score = ps.c[f"{p.goal}_score"]
        rel_col = ps.c[f"{p.goal}_reliability"]
    season = p.season
    if season is None:
        season = db.scalar(select(ps.c.season_label).order_by(ps.c.season_start.desc()).limit(1))
    age_max = p.age_max
    if age_max is None:
        age_max = cfg.age.max_search_age_by_goal.get(p.goal, cfg.age.max_search_age)

    where: list[ColumnElement[bool]] = [ps.c.season_label == season, ps.c.age <= age_max]
    if p.age_min is not None:
        where.append(ps.c.age >= p.age_min)
    if p.macro:
        where.append(ps.c.macro.in_(p.macro))
    if p.position:
        where.append(ps.c.position.in_(p.position))
    if p.competition_id:
        where.append(ps.c.competition_id.in_(p.competition_id))
    if p.competition_level:
        where.append(ps.c.competition_level.in_(p.competition_level))
    if p.min_minutes:
        where.append(ps.c.minutes >= p.min_minutes)
    if p.min_reliability != "low":
        ok = [r for r, v in RANK.items() if v >= RANK[p.min_reliability]]
        where.append(rel_col.in_(ok))
    if p.eu is not None:
        where.append(ps.c.is_eu.is_(p.eu))
    if p.nationality:
        where.append(ps.c.nationalities.any(p.nationality.upper()))
    if p.q:
        words = [w for w in p.q.lower().split() if w]
        where.append(and_(*[ps.c.search_name.contains(w, autoescape=True) for w in words]))
    cond = and_(true(), *where)

    total = db.scalar(select(func.count()).select_from(ps).where(cond)) or 0
    key = {
        "score": score,
        "level": ps.c.level,
        "talent_index": ps.c.talent_index,
        "promotion": ps.c.promotion_prob,
        "age": ps.c.age,
        "minutes": ps.c.minutes,
        "name": ps.c.search_name,
    }[p.sort]
    ordering = key.desc().nulls_last() if p.order == "desc" else key.asc().nulls_last()
    rows = db.execute(
        select(ps, score.label("_score"))
        .where(cond)
        .order_by(ordering, ps.c.player_id)
        .limit(p.page_size)
        .offset((p.page - 1) * p.page_size)
    ).all()
    return total, list(rows), season, weights
