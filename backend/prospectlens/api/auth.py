"""Login con sessione in DB e cookie httpOnly; gestione utenti dell'organizzazione."""

import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from prospectlens.api.deps import DB, SESSION_COOKIE, OrgAdmin, User, hash_token
from prospectlens.db import models as m
from prospectlens.settings import get_settings

router = APIRouter(prefix="/api/auth", tags=["auth"])
users_router = APIRouter(prefix="/api/org/users", tags=["organizzazione"])

SESSION_DAYS = 14
_hasher = PasswordHasher()
_DUMMY_HASH = _hasher.hash("password-che-non-esiste")  # tempi uguali anche se l'email non c'è


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


class _Limiter:
    """Login falliti per email e per IP. shortcut: in memoria, vale per una sola
    istanza dell'API; con più istanze serve un contatore condiviso (es. in Postgres)."""

    def __init__(self, attempts: int = 10, window_s: int = 900) -> None:
        self.attempts, self.window_s = attempts, window_s
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def blocked(self, *keys: str) -> bool:
        now = time.monotonic()
        with self._lock:
            for key in keys:
                q = self._hits[key]
                while q and q[0] < now - self.window_s:
                    q.popleft()
            return any(len(self._hits[k]) >= self.attempts for k in keys)

    def fail(self, *keys: str) -> None:
        with self._lock:
            for key in keys:
                self._hits[key].append(time.monotonic())


login_limiter = _Limiter()
Email = Annotated[str, Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=255)]


class LoginIn(BaseModel):
    email: Email
    password: str = Field(min_length=1, max_length=256)


class Me(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    organization_id: int
    organization_name: str
    tour_completed: bool


def _me(db: DB, user: m.AppUser) -> Me:
    org = db.get(m.Organization, user.organization_id)
    assert org is not None
    return Me(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        organization_id=org.id,
        organization_name=org.name,
        tour_completed=user.tour_completed,
    )


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: DB) -> Me:
    ip = request.client.host if request.client else "?"
    email = body.email.lower()
    keys = (f"email:{email}", f"ip:{ip}")
    if login_limiter.blocked(*keys):
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, "Troppi tentativi: riprova tra 15 minuti."
        )
    user = db.scalar(select(m.AppUser).where(m.AppUser.email == email))
    valid = verify_password(user.password_hash if user else _DUMMY_HASH, body.password)
    if user is None or not valid or not user.is_active:
        login_limiter.fail(*keys)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Email o password non corretti.")
    token = secrets.token_urlsafe(32)
    expires = datetime.now(UTC) + timedelta(days=SESSION_DAYS)
    db.execute(delete(m.UserSession).where(m.UserSession.expires_at < datetime.now(UTC)))
    db.add(m.UserSession(user_id=user.id, token_hash=hash_token(token), expires_at=expires))
    db.commit()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=SESSION_DAYS * 86400,
        httponly=True,
        secure=get_settings().cookie_secure,
        samesite="lax",
        path="/",
    )
    return _me(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request, response: Response, db: DB) -> None:
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        db.execute(delete(m.UserSession).where(m.UserSession.token_hash == hash_token(token)))
        db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me")
def me(user: User, db: DB) -> Me:
    return _me(db, user)


class TourIn(BaseModel):
    tour_completed: bool


@router.patch("/me")
def update_me(body: TourIn, user: User, db: DB) -> Me:
    user.tour_completed = body.tour_completed
    db.commit()
    return _me(db, user)


# --------------------------------------------------------------------------- utenti


class UserIn(BaseModel):
    email: Email
    full_name: str = Field(min_length=1, max_length=128)
    password: str = Field(min_length=12, max_length=256, description="almeno 12 caratteri")
    role: Literal["org_admin", "scout"] = "scout"


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    role: str
    is_active: bool


def _user_out(u: m.AppUser) -> UserOut:
    return UserOut(
        id=u.id, email=u.email, full_name=u.full_name, role=u.role, is_active=u.is_active
    )


@users_router.get("")
def list_users(admin: OrgAdmin, db: DB) -> list[UserOut]:
    rows = db.scalars(
        select(m.AppUser)
        .where(m.AppUser.organization_id == admin.organization_id)
        .order_by(m.AppUser.full_name)
    )
    return [_user_out(u) for u in rows]


@users_router.post("", status_code=status.HTTP_201_CREATED)
def create_user(body: UserIn, admin: OrgAdmin, db: DB) -> UserOut:
    email = body.email.lower()
    if db.scalar(select(m.AppUser.id).where(m.AppUser.email == email)):
        raise HTTPException(status.HTTP_409_CONFLICT, "Esiste già un utente con questa email.")
    user = m.AppUser(
        organization_id=admin.organization_id,
        email=email,
        full_name=body.full_name,
        password_hash=hash_password(body.password),
        role=body.role,
    )
    db.add(user)
    db.commit()
    return _user_out(user)


class PasswordIn(BaseModel):
    password: str = Field(min_length=12, max_length=256, description="almeno 12 caratteri")


@users_router.post("/{user_id}/password", status_code=status.HTTP_204_NO_CONTENT)
def reset_password(user_id: int, body: PasswordIn, admin: OrgAdmin, db: DB) -> None:
    """Nuova password scelta dall'amministratore (senza email: lo comunica lui). Chiude le
    sessioni aperte dell'utente."""
    user = db.get(m.AppUser, user_id)
    if user is None or user.organization_id != admin.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utente non trovato.")
    user.password_hash = hash_password(body.password)
    db.execute(delete(m.UserSession).where(m.UserSession.user_id == user.id))
    db.commit()


class UserPatch(BaseModel):
    is_active: bool | None = None
    role: Literal["org_admin", "scout"] | None = None


@users_router.patch("/{user_id}")
def update_user(user_id: int, body: UserPatch, admin: OrgAdmin, db: DB) -> UserOut:
    user = db.get(m.AppUser, user_id)
    if user is None or user.organization_id != admin.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Utente non trovato.")
    if user.id == admin.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Non puoi modificare il tuo account qui.")
    if body.is_active is not None:
        user.is_active = body.is_active
        if not body.is_active:
            db.execute(delete(m.UserSession).where(m.UserSession.user_id == user.id))
    if body.role is not None:
        user.role = body.role
    db.commit()
    return _user_out(user)
