"""Area amministratore: forza delle leghe e stato dei dati. Per `org_admin` e
`platform_admin`. Un solo database per installazione: un coefficiente vale per tutti i club."""

from datetime import datetime

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from prospectlens.api.deps import DB, OrgAdmin
from prospectlens.db import models as m

router = APIRouter(prefix="/api/admin", tags=["amministrazione"])


class LeagueStrengthOut(BaseModel):
    competition_id: int
    name: str
    group_code: str | None
    level: int
    coefficient: float
    default_coefficient: float
    n_movers: int
    source: str  # estimated | admin


class CoefficientIn(BaseModel):
    coefficient: float = Field(ge=-5, le=5)


class DataStatusRow(BaseModel):
    competition: str
    group_code: str | None
    season: str
    source: str
    fetched_at: datetime
    matches: int
    stat_rows: int
    appearances: int
    data_types: list[str]


def _strength_rows(db: DB) -> list[LeagueStrengthOut]:
    q = (
        select(m.LeagueStrength, m.Competition)
        .join(m.Competition, m.Competition.id == m.LeagueStrength.competition_id)
        .order_by(m.Competition.level, m.Competition.name, m.Competition.group_code)
    )
    return [
        LeagueStrengthOut(
            competition_id=c.id,
            name=c.name,
            group_code=c.group_code,
            level=c.level,
            coefficient=ls.coefficient,
            default_coefficient=ls.default_coefficient,
            n_movers=ls.n_movers,
            source=ls.source,
        )
        for ls, c in db.execute(q)
    ]


@router.get("/league-strength")
def league_strength(db: DB, _: OrgAdmin) -> list[LeagueStrengthOut]:
    return _strength_rows(db)


@router.put("/league-strength/{competition_id}")
def set_league_strength(
    competition_id: int, body: CoefficientIn, db: DB, _: OrgAdmin
) -> LeagueStrengthOut:
    """Fissa il coefficiente: la pipeline non lo ricalcola più. Vale dal prossimo calcolo."""
    ls = db.scalar(
        select(m.LeagueStrength).where(m.LeagueStrength.competition_id == competition_id)
    )
    if ls is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Competizione senza coefficiente.")
    ls.coefficient, ls.source = body.coefficient, "admin"
    db.commit()
    return next(r for r in _strength_rows(db) if r.competition_id == competition_id)


@router.delete("/league-strength/{competition_id}")
def release_league_strength(competition_id: int, db: DB, _: OrgAdmin) -> LeagueStrengthOut:
    """Torna alla stima della pipeline (al prossimo calcolo)."""
    ls = db.scalar(
        select(m.LeagueStrength).where(m.LeagueStrength.competition_id == competition_id)
    )
    if ls is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Competizione senza coefficiente.")
    ls.source = "estimated"
    db.commit()
    return next(r for r in _strength_rows(db) if r.competition_id == competition_id)


@router.get("/data-status")
def data_status(db: DB, _: OrgAdmin) -> list[DataStatusRow]:
    """Per competizione e stagione: fonte, data dell'import e quante righe ci sono."""
    matches = (
        select(m.Match.competition_id, m.Match.season_id, func.count().label("n"))
        .group_by(m.Match.competition_id, m.Match.season_id)
        .subquery()
    )
    stats = (
        select(
            m.PlayerSeasonStats.competition_id,
            m.PlayerSeasonStats.season_id,
            func.count().label("n"),
        )
        .group_by(m.PlayerSeasonStats.competition_id, m.PlayerSeasonStats.season_id)
        .subquery()
    )
    apps = (
        select(m.Match.competition_id, m.Match.season_id, func.count().label("n"))
        .join(m.Appearance, m.Appearance.match_id == m.Match.id)
        .group_by(m.Match.competition_id, m.Match.season_id)
        .subquery()
    )
    q = (
        select(
            m.Competition.name,
            m.Competition.group_code,
            m.Season.label,
            m.DataSource.provider,
            m.DataSource.fetched_at,
            func.coalesce(matches.c.n, 0),
            func.coalesce(stats.c.n, 0),
            func.coalesce(apps.c.n, 0),
            m.CompetitionSeason.data_types,
        )
        .select_from(m.CompetitionSeason)
        .join(m.Competition, m.Competition.id == m.CompetitionSeason.competition_id)
        .join(m.Season, m.Season.id == m.CompetitionSeason.season_id)
        .join(m.DataSource, m.DataSource.id == m.CompetitionSeason.source_id)
        .outerjoin(
            matches,
            (matches.c.competition_id == m.Competition.id) & (matches.c.season_id == m.Season.id),
        )
        .outerjoin(
            stats,
            (stats.c.competition_id == m.Competition.id) & (stats.c.season_id == m.Season.id),
        )
        .outerjoin(
            apps, (apps.c.competition_id == m.Competition.id) & (apps.c.season_id == m.Season.id)
        )
        .order_by(m.Season.start_date.desc(), m.Competition.level, m.Competition.name)
    )
    return [
        DataStatusRow(
            competition=name,
            group_code=group,
            season=season,
            source=source,
            fetched_at=fetched,
            matches=n_m,
            stat_rows=n_s,
            appearances=n_a,
            data_types=list(types or []),
        )
        for name, group, season, source, fetched, n_m, n_s, n_a, types in db.execute(q)
    ]
