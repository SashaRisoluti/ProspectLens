"""Dipendenze comuni: sessione DB, configurazione, utente collegato."""

import hashlib
from collections.abc import Iterator
from datetime import UTC, datetime
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from prospectlens.config import SportConfig, load_sport
from prospectlens.db import models as m
from prospectlens.db.session import new_session
from prospectlens.settings import get_settings

SESSION_COOKIE = "pl_session"


def get_db() -> Iterator[Session]:
    with new_session() as session:
        yield session


@lru_cache
def get_cfg() -> SportConfig:
    return load_sport(get_settings().config_dir)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


DB = Annotated[Session, Depends(get_db)]
Cfg = Annotated[SportConfig, Depends(get_cfg)]


def current_user(request: Request, db: DB) -> m.AppUser:
    token = request.cookies.get(SESSION_COOKIE)
    user = None
    if token:
        user = db.scalar(
            select(m.AppUser)
            .join(m.UserSession, m.UserSession.user_id == m.AppUser.id)
            .where(
                m.UserSession.token_hash == hash_token(token),
                m.UserSession.expires_at > datetime.now(UTC),
                m.AppUser.is_active,
            )
        )
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sessione scaduta: accedi di nuovo.")
    return user


User = Annotated[m.AppUser, Depends(current_user)]


def org_admin(user: User) -> m.AppUser:
    if user.role not in ("org_admin", "platform_admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Serve il ruolo di amministratore.")
    return user


OrgAdmin = Annotated[m.AppUser, Depends(org_admin)]
