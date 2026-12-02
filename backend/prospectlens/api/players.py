"""Ricerca con lente e filtri (vista `player_search`), profilo, confronto."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import (
    ColumnElement,
    Integer,
    and_,
    column,
    func,
    literal,
    or_,
    select,
    table,
    true,
)

from prospectlens.api.deps import DB, Cfg, User
from prospectlens.db import models as m

router = APIRouter(prefix="/api", tags=["giocatori"])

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


class LensScore(BaseModel):
    status: str | None  # ok | insufficient_history | not_available; None = non calcolata
    score: float | None
    ci_low: float | None
    ci_high: float | None
    reliability: str | None


class PlayerRow(BaseModel):
    player_id: int
    season_id: int
    season_label: str
    name: str
    birth_date: date | None
    age: float | None
    position: str
    macro: str | None
    nationalities: list[str]
    is_eu: bool
    competition_id: int | None
    competition_name: str | None
    group_code: str | None
    competition_level: int | None
    team_id: int | None
    team_name: str | None
    minutes: int | None
    level: float | None
    talent_index: float | None
    promotion_prob: float | None  # salto di categoria, 0-1; None dove non stimabile
    reliability: str
    seasons_observed: int | None
    lenses: dict[str, LensScore]
    score: float | None  # punteggio della lente scelta (o della lente personalizzata)


class SearchOut(BaseModel):
    total: int
    page: int
    page_size: int
    goal: str
    weights: dict[str, int] | None
    season_label: str | None
    items: list[PlayerRow]


def _row(r: Any, score: float | None) -> PlayerRow:
    return PlayerRow(
        player_id=r.player_id,
        season_id=r.season_id,
        season_label=r.season_label,
        name=f"{r.first_name} {r.last_name}".strip(),
        birth_date=r.birth_date,
        age=r.age,
        position=r.position,
        macro=r.macro,
        nationalities=list(r.nationalities or []),
        is_eu=r.is_eu,
        competition_id=r.competition_id,
        competition_name=r.competition_name,
        group_code=r.group_code,
        competition_level=r.competition_level,
        team_id=r.team_id,
        team_name=r.team_name,
        minutes=r.minutes,
        level=r.level,
        talent_index=r.talent_index,
        promotion_prob=r.promotion_prob,
        reliability=r.reliability,
        seasons_observed=r.seasons_observed,
        lenses={
            g: LensScore(
                status=getattr(r, f"{g}_status"),
                score=getattr(r, f"{g}_score"),
                ci_low=getattr(r, f"{g}_ci_low"),
                ci_high=getattr(r, f"{g}_ci_high"),
                reliability=getattr(r, f"{g}_reliability"),
            )
            for g in LENSES
        },
        score=score,
    )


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


@router.get("/search")
def search(
    db: DB,
    cfg: Cfg,
    _: User,
    goal: Literal["growth", "impact", "longevity", "jump", "custom"] = "growth",
    w_growth: Annotated[int, Query(ge=0, le=100)] = 0,
    w_impact: Annotated[int, Query(ge=0, le=100)] = 0,
    w_longevity: Annotated[int, Query(ge=0, le=100)] = 0,
    season: str | None = Query(None, description="es. 2024-25; vuoto = l'ultima"),
    macro: Annotated[list[str] | None, Query()] = None,
    position: Annotated[list[str] | None, Query()] = None,
    age_min: Annotated[float | None, Query(ge=0)] = None,
    age_max: Annotated[float | None, Query(ge=0, description="vuoto = tetto della lente")] = None,
    competition_id: Annotated[list[int] | None, Query()] = None,
    competition_level: Annotated[list[int] | None, Query()] = None,
    min_minutes: Annotated[int, Query(ge=0)] = 0,
    min_reliability: Literal["low", "medium", "high"] = "low",
    eu: bool | None = None,
    nationality: str | None = None,
    q: Annotated[str | None, Query(max_length=64)] = None,
    sort: str = "score",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 25,
) -> SearchOut:
    if sort not in SORTS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Ordinamento non valido: {sort}")
    weights = None
    if goal == "custom":
        weights = {"growth": w_growth, "impact": w_impact, "longevity": w_longevity}
        if sum(weights.values()) != 100:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "Nella lente personalizzata i pesi sommano 100.",
            )
        score = _custom_score(weights)
        rel_col = ps.c.reliability  # la personalizzata filtra sull'affidabilità del Livello
    else:
        score = ps.c[f"{goal}_score"]
        rel_col = ps.c[f"{goal}_reliability"]
    if season is None:
        season = db.scalar(select(ps.c.season_label).order_by(ps.c.season_start.desc()).limit(1))
    if age_max is None:
        age_max = cfg.age.max_search_age_by_goal.get(goal, cfg.age.max_search_age)

    where: list[ColumnElement[bool]] = [ps.c.season_label == season, ps.c.age <= age_max]
    if age_min is not None:
        where.append(ps.c.age >= age_min)
    if macro:
        where.append(ps.c.macro.in_(macro))
    if position:
        where.append(ps.c.position.in_(position))
    if competition_id:
        where.append(ps.c.competition_id.in_(competition_id))
    if competition_level:
        where.append(ps.c.competition_level.in_(competition_level))
    if min_minutes:
        where.append(ps.c.minutes >= min_minutes)
    if min_reliability != "low":
        ok = [r for r, v in RANK.items() if v >= RANK[min_reliability]]
        where.append(rel_col.in_(ok))
    if eu is not None:
        where.append(ps.c.is_eu.is_(eu))
    if nationality:
        where.append(ps.c.nationalities.any(nationality.upper()))
    if q:
        words = [w for w in q.lower().split() if w]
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
    }[sort]
    ordering = key.desc().nulls_last() if order == "desc" else key.asc().nulls_last()
    rows = db.execute(
        select(ps, score.label("_score"))
        .where(cond)
        .order_by(ordering, ps.c.player_id)
        .limit(page_size)
        .offset((page - 1) * page_size)
    ).all()
    return SearchOut(
        total=total,
        page=page,
        page_size=page_size,
        goal=goal,
        weights=weights,
        season_label=season,
        items=[_row(r, r._score) for r in rows],
    )


# --------------------------------------------------------------------------- profilo


class MetricValue(BaseModel):
    raw: float
    est: float
    pct: float


class SeasonDetail(BaseModel):
    row: PlayerRow
    metrics: dict[str, MetricValue]
    level_components: dict[str, Any]
    data_used: dict[str, Any]
    lens_components: dict[str, dict[str, Any]]


class Profile(BaseModel):
    player_id: int
    name: str
    birth_date: date | None
    nationalities: list[str]
    foot: str | None
    height_cm: int | None
    position: str
    seasons: list[SeasonDetail]  # dalla più recente
    shortlist_ids: list[int]


def _season_details(db: DB, player_ids: list[int], season: str | None) -> list[SeasonDetail]:
    cond: ColumnElement[bool] = ps.c.player_id.in_(player_ids)
    if season:
        cond = and_(cond, ps.c.season_label == season)
    rows = db.execute(select(ps).where(cond).order_by(ps.c.season_start.desc())).all()
    if not rows:
        return []
    keys = [(r.player_id, r.season_id) for r in rows]
    stats = {
        (s.player_id, s.season_id): s.per90 or {}
        for s in db.scalars(
            select(m.PlayerSeasonStats)
            .where(m.PlayerSeasonStats.player_id.in_(player_ids))
            .order_by(m.PlayerSeasonStats.minutes)  # vince la squadra con più minuti
        )
    }
    scores = {
        (s.player_id, s.season_id): s
        for s in db.scalars(
            select(m.PlayerScore).where(
                or_(
                    *[
                        and_(m.PlayerScore.player_id == p, m.PlayerScore.season_id == s)
                        for p, s in keys
                    ]
                )
            )
        )
    }
    lenses: dict[tuple[int, int], dict[str, dict[str, Any]]] = {}
    for g in db.scalars(
        select(m.PlayerGoalScore).where(m.PlayerGoalScore.player_id.in_(player_ids))
    ):
        lenses.setdefault((g.player_id, g.season_id), {})[g.goal_code] = g.components
    out = []
    for r in rows:
        k = (r.player_id, r.season_id)
        sc = scores.get(k)
        out.append(
            SeasonDetail(
                row=_row(r, None),
                metrics={c: MetricValue(**v) for c, v in stats.get(k, {}).items()},
                level_components=sc.components if sc else {},
                data_used=sc.data_used if sc else {},
                lens_components=lenses.get(k, {}),
            )
        )
    return out


@router.get("/players/{player_id}")
def profile(player_id: int, db: DB, user: User) -> Profile:
    p = db.get(m.Player, player_id)
    if p is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Giocatore non trovato.")
    shortlists = db.scalars(
        select(m.ShortlistItem.shortlist_id)
        .join(m.Shortlist, m.Shortlist.id == m.ShortlistItem.shortlist_id)
        .where(
            m.ShortlistItem.player_id == player_id,
            m.Shortlist.organization_id == user.organization_id,
        )
    )
    return Profile(
        player_id=p.id,
        name=f"{p.first_name} {p.last_name}".strip(),
        birth_date=p.birth_date,
        nationalities=list(p.nationalities),
        foot=p.foot,
        height_cm=p.height_cm,
        position=p.primary_position,
        seasons=_season_details(db, [player_id], None),
        shortlist_ids=list(shortlists),
    )


@router.get("/compare")
def compare(
    db: DB,
    _: User,
    ids: Annotated[list[int], Query(min_length=2, max_length=4)],
    season: str | None = None,
) -> list[SeasonDetail]:
    """Una stagione per giocatore (quella indicata o la più recente), nell'ordine di `ids`."""
    details = _season_details(db, ids, season)
    latest: dict[int, SeasonDetail] = {}
    for d in details:  # già in ordine dalla stagione più recente
        latest.setdefault(d.row.player_id, d)
    return [latest[i] for i in ids if i in latest]
