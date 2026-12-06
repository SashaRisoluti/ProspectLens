"""Ricerca con lente e filtri (vista `player_search`), profilo, confronto."""

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import (
    ColumnElement,
    and_,
    or_,
    select,
)

from prospectlens.api.deps import DB, Cfg, User
from prospectlens.db import models as m
from prospectlens.search import LENSES, SearchError, SearchParams, ps, run_search

router = APIRouter(prefix="/api", tags=["giocatori"])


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


@router.get("/search")
def search(db: DB, cfg: Cfg, _: User, p: Annotated[SearchParams, Query()]) -> SearchOut:
    try:
        total, rows, season, weights = run_search(db, cfg, p)
    except SearchError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from None
    return SearchOut(
        total=total,
        page=p.page,
        page_size=p.page_size,
        goal=p.goal,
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
