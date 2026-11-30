"""Configurazione per l'interfaccia: lenti, metriche, ruoli, legende e glossario dal YAML,
competizioni e stagioni dai dati."""

from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel
from sqlalchemy import select

from prospectlens.api.deps import DB, Cfg, User
from prospectlens.api.players import ps
from prospectlens.config import AgeConfig, Goal, HelpText, Metric, NamedCode, Roles
from prospectlens.db import models as m

router = APIRouter(prefix="/api", tags=["configurazione"])


class CompetitionOut(BaseModel):
    id: int
    name: str
    group_code: str | None
    level: int


class ConfigOut(BaseModel):
    sport: NamedCode
    age: AgeConfig
    goals: list[Goal]
    metrics: list[Metric]
    roles: Roles
    data_types: list[NamedCode]
    reliability_levels: dict[Literal["high", "medium", "low"], HelpText]
    glossary: list[HelpText]
    competitions: list[CompetitionOut]
    seasons: list[str]  # dalla più recente
    positions: list[str]  # ruoli presenti nei dati (i dati reali hanno solo i macro-ruoli)
    data_mode: Literal["demo", "real"]  # demo = solo dati mock
    data_sources: list[str]


@router.get("/config")
def get_config(db: DB, cfg: Cfg, _: User) -> ConfigOut:
    comps = db.scalars(
        select(m.Competition).order_by(
            m.Competition.level, m.Competition.name, m.Competition.group_code
        )
    )
    seasons = db.execute(
        select(ps.c.season_label, ps.c.season_start).distinct().order_by(ps.c.season_start.desc())
    ).all()
    positions = db.scalars(select(ps.c.position).distinct()).all()
    sources = sorted(set(db.scalars(select(m.DataSource.provider).distinct()).all()))
    return ConfigOut(
        sport=cfg.sport,
        age=cfg.age,
        goals=cfg.goals,
        metrics=cfg.metrics,
        roles=cfg.roles,
        data_types=cfg.data_types,
        reliability_levels=cfg.reliability_levels,
        glossary=cfg.glossary,
        competitions=[
            CompetitionOut(id=c.id, name=c.name, group_code=c.group_code, level=c.level)
            for c in comps
        ],
        seasons=[s.season_label for s in seasons],
        positions=sorted(positions),
        data_mode="demo" if set(sources) <= {"mock"} else "real",
        data_sources=sources,
    )
