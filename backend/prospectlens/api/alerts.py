"""Ricerche salvate e avvisi in piattaforma. Tutto limitato al club dell'utente: le risorse di
un altro club rispondono 404."""

from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update

from prospectlens.api.deps import DB, Cfg, User
from prospectlens.db import models as m
from prospectlens.pipeline.alerts import refresh_alerts
from prospectlens.search import SearchParams

router = APIRouter(prefix="/api", tags=["ricerche e avvisi"])

# parametri che definiscono la ricerca: pagina e ordinamento no (gli avvisi seguono la lente)
_FILTER_KEYS = {
    "season",
    "macro",
    "position",
    "age_min",
    "age_max",
    "competition_id",
    "competition_level",
    "min_minutes",
    "min_reliability",
    "eu",
    "nationality",
    "q",
}
_WEIGHT_KEYS = {"w_growth", "w_impact", "w_longevity"}


class SavedSearchIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    params: SearchParams


class SavedSearchOut(BaseModel):
    id: int
    name: str
    params: dict[str, Any]  # parametri di /api/search, per riaprire la ricerca
    unread: int
    created_at: datetime


class AlertOut(BaseModel):
    id: int
    saved_search_id: int
    saved_search_name: str
    player_id: int
    player_name: str
    season_label: str
    created_at: datetime
    read: bool


def _out(ss: m.SavedSearch, unread: int) -> SavedSearchOut:
    params = {"goal": ss.goal_code, **ss.weights, **ss.filters}
    return SavedSearchOut(
        id=ss.id, name=ss.name, params=params, unread=unread, created_at=ss.created_at
    )


def _own(db: DB, user: m.AppUser, search_id: int) -> m.SavedSearch:
    ss = db.get(m.SavedSearch, search_id)
    if ss is None or ss.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ricerca non trovata.")
    return ss


@router.get("/saved-searches")
def list_saved_searches(db: DB, user: User) -> list[SavedSearchOut]:
    unread = dict(
        db.execute(
            select(m.Alert.saved_search_id, func.count())
            .where(m.Alert.organization_id == user.organization_id, m.Alert.read_at.is_(None))
            .group_by(m.Alert.saved_search_id)
        ).all()
    )
    rows = db.scalars(
        select(m.SavedSearch)
        .where(m.SavedSearch.organization_id == user.organization_id)
        .order_by(m.SavedSearch.name)
    )
    return [_out(ss, unread.get(ss.id, 0)) for ss in rows]


@router.post("/saved-searches", status_code=status.HTTP_201_CREATED)
def create_saved_search(body: SavedSearchIn, db: DB, cfg: Cfg, user: User) -> SavedSearchOut:
    p = body.params.model_dump(exclude_unset=True)
    ss = m.SavedSearch(
        organization_id=user.organization_id,
        user_id=user.id,
        name=body.name,
        goal_code=body.params.goal,
        weights={k: v for k, v in p.items() if k in _WEIGHT_KEYS},
        filters={k: v for k, v in p.items() if k in _FILTER_KEYS},
    )
    db.add(ss)
    db.flush()
    refresh_alerts(db, cfg, ss)  # base di partenza: gli avvisi arriveranno dai prossimi calcoli
    db.commit()
    db.refresh(ss)
    return _out(ss, 0)


@router.delete("/saved-searches/{search_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_saved_search(search_id: int, db: DB, user: User) -> None:
    db.delete(_own(db, user, search_id))
    db.commit()


@router.get("/alerts")
def list_alerts(db: DB, user: User, unread: bool = False, limit: int = 100) -> list[AlertOut]:
    q = (
        select(m.Alert, m.SavedSearch.name, m.Player, m.Season.label)
        .join(m.SavedSearch, m.SavedSearch.id == m.Alert.saved_search_id)
        .join(m.Player, m.Player.id == m.Alert.player_id)
        .join(m.Season, m.Season.id == m.Alert.season_id)
        .where(m.Alert.organization_id == user.organization_id)
        .order_by(m.Alert.created_at.desc(), m.Alert.id.desc())
        .limit(min(max(limit, 1), 500))
    )
    if unread:
        q = q.where(m.Alert.read_at.is_(None))
    return [
        AlertOut(
            id=a.id,
            saved_search_id=a.saved_search_id,
            saved_search_name=name,
            player_id=a.player_id,
            player_name=f"{p.first_name} {p.last_name}".strip(),
            season_label=season,
            created_at=a.created_at,
            read=a.read_at is not None,
        )
        for a, name, p, season in db.execute(q)
    ]


@router.get("/alerts/unread-count")
def unread_count(db: DB, user: User) -> dict[str, int]:
    n = db.scalar(
        select(func.count()).where(
            m.Alert.organization_id == user.organization_id, m.Alert.read_at.is_(None)
        )
    )
    return {"unread": n or 0}


@router.post("/alerts/read", status_code=status.HTTP_204_NO_CONTENT)
def read_all(db: DB, user: User) -> None:
    db.execute(
        update(m.Alert)
        .where(m.Alert.organization_id == user.organization_id, m.Alert.read_at.is_(None))
        .values(read_at=datetime.now(UTC))
    )
    db.commit()


@router.post("/alerts/{alert_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read_one(alert_id: int, db: DB, user: User) -> None:
    alert = db.get(m.Alert, alert_id)
    if alert is None or alert.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Avviso non trovato.")
    if alert.read_at is None:
        alert.read_at = datetime.now(UTC)
        db.commit()
