"""Shortlist e note. Ogni lettura e scrittura è limitata all'organizzazione dell'utente:
una risorsa di un altro club risponde 404, come se non esistesse."""

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select

from prospectlens.api.deps import DB, User
from prospectlens.api.players import PlayerRow, _row
from prospectlens.db import models as m
from prospectlens.search import ps

router = APIRouter(prefix="/api", tags=["shortlist e note"])

ItemStatus = Literal["to_watch", "watched", "negotiating", "discarded"]


class ShortlistIn(BaseModel):
    name: str = Field(min_length=1, max_length=128)
    role_code: str | None = Field(None, max_length=8)


class ShortlistOut(BaseModel):
    id: int
    name: str
    role_code: str | None
    items: int
    created_at: datetime


class ItemIn(BaseModel):
    player_id: int


class ItemPatch(BaseModel):
    status: ItemStatus


class ItemOut(BaseModel):
    player_id: int
    status: str
    added_at: datetime
    player: PlayerRow | None  # stagione più recente; None se il giocatore non ha punteggi


class ShortlistDetail(ShortlistOut):
    entries: list[ItemOut]


def _shortlist(db: DB, user: m.AppUser, shortlist_id: int) -> m.Shortlist:
    sl = db.get(m.Shortlist, shortlist_id)
    if sl is None or sl.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Shortlist non trovata.")
    return sl


def _out(sl: m.Shortlist, n: int) -> ShortlistOut:
    return ShortlistOut(
        id=sl.id, name=sl.name, role_code=sl.role_code, items=n, created_at=sl.created_at
    )


@router.get("/shortlists")
def list_shortlists(db: DB, user: User) -> list[ShortlistOut]:
    rows = db.execute(
        select(m.Shortlist, func.count(m.ShortlistItem.id))
        .outerjoin(m.ShortlistItem, m.ShortlistItem.shortlist_id == m.Shortlist.id)
        .where(m.Shortlist.organization_id == user.organization_id)
        .group_by(m.Shortlist.id)
        .order_by(m.Shortlist.name)
    ).all()
    return [_out(sl, n) for sl, n in rows]


@router.post("/shortlists", status_code=status.HTTP_201_CREATED)
def create_shortlist(body: ShortlistIn, db: DB, user: User) -> ShortlistOut:
    sl = m.Shortlist(
        organization_id=user.organization_id,
        name=body.name,
        role_code=body.role_code,
        created_by=user.id,
    )
    db.add(sl)
    db.commit()
    db.refresh(sl)  # created_at viene dal database
    return _out(sl, 0)


@router.get("/shortlists/{shortlist_id}")
def get_shortlist(shortlist_id: int, db: DB, user: User) -> ShortlistDetail:
    sl = _shortlist(db, user, shortlist_id)
    items = list(
        db.scalars(
            select(m.ShortlistItem)
            .where(m.ShortlistItem.shortlist_id == sl.id)
            .order_by(m.ShortlistItem.added_at)
        )
    )
    latest: dict[int, Any] = {}
    if items:
        rows = db.execute(
            select(ps)
            .where(ps.c.player_id.in_([i.player_id for i in items]))
            .order_by(ps.c.season_start.desc())
        ).all()
        for r in rows:
            latest.setdefault(r.player_id, r)
    entries = [
        ItemOut(
            player_id=i.player_id,
            status=i.status,
            added_at=i.added_at,
            player=_row(latest[i.player_id], None) if i.player_id in latest else None,
        )
        for i in items
    ]
    return ShortlistDetail(**_out(sl, len(items)).model_dump(), entries=entries)


@router.patch("/shortlists/{shortlist_id}")
def rename_shortlist(shortlist_id: int, body: ShortlistIn, db: DB, user: User) -> ShortlistOut:
    sl = _shortlist(db, user, shortlist_id)
    sl.name, sl.role_code = body.name, body.role_code
    db.commit()
    n = db.scalar(select(func.count()).where(m.ShortlistItem.shortlist_id == sl.id)) or 0
    return _out(sl, n)


@router.delete("/shortlists/{shortlist_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_shortlist(shortlist_id: int, db: DB, user: User) -> None:
    db.delete(_shortlist(db, user, shortlist_id))
    db.commit()


@router.post("/shortlists/{shortlist_id}/items", status_code=status.HTTP_201_CREATED)
def add_item(shortlist_id: int, body: ItemIn, response: Response, db: DB, user: User) -> ItemOut:
    """Aggiunge un giocatore. Se c'è già risponde 200 con la voce esistente: così
    "annulla la rimozione" è la stessa chiamata."""
    sl = _shortlist(db, user, shortlist_id)
    if db.get(m.Player, body.player_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Giocatore non trovato.")
    item = db.scalar(
        select(m.ShortlistItem).where(
            m.ShortlistItem.shortlist_id == sl.id, m.ShortlistItem.player_id == body.player_id
        )
    )
    if item is None:
        item = m.ShortlistItem(shortlist_id=sl.id, player_id=body.player_id, added_by=user.id)
        db.add(item)
        db.commit()
        db.refresh(item)
    else:
        response.status_code = status.HTTP_200_OK
    return ItemOut(
        player_id=item.player_id, status=item.status, added_at=item.added_at, player=None
    )


def _item(db: DB, sl: m.Shortlist, player_id: int) -> m.ShortlistItem:
    item = db.scalar(
        select(m.ShortlistItem).where(
            m.ShortlistItem.shortlist_id == sl.id, m.ShortlistItem.player_id == player_id
        )
    )
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Giocatore non presente nella shortlist.")
    return item


@router.patch("/shortlists/{shortlist_id}/items/{player_id}")
def update_item(shortlist_id: int, player_id: int, body: ItemPatch, db: DB, user: User) -> ItemOut:
    item = _item(db, _shortlist(db, user, shortlist_id), player_id)
    item.status = body.status
    db.commit()
    return ItemOut(
        player_id=item.player_id, status=item.status, added_at=item.added_at, player=None
    )


@router.delete(
    "/shortlists/{shortlist_id}/items/{player_id}", status_code=status.HTTP_204_NO_CONTENT
)
def remove_item(shortlist_id: int, player_id: int, db: DB, user: User) -> None:
    db.delete(_item(db, _shortlist(db, user, shortlist_id), player_id))
    db.commit()


# --------------------------------------------------------------------------- note


class NoteIn(BaseModel):
    body: str = Field(min_length=1, max_length=10_000)


class NoteOut(BaseModel):
    id: int
    player_id: int
    body: str
    author_id: int | None
    author_name: str | None
    created_at: datetime
    updated_at: datetime


def _note_out(db: DB, n: m.Note) -> NoteOut:
    author = db.get(m.AppUser, n.author_id) if n.author_id else None
    return NoteOut(
        id=n.id,
        player_id=n.player_id,
        body=n.body,
        author_id=n.author_id,
        author_name=author.full_name if author else None,
        created_at=n.created_at,
        updated_at=n.updated_at,
    )


@router.get("/players/{player_id}/notes")
def list_notes(player_id: int, db: DB, user: User) -> list[NoteOut]:
    notes = db.scalars(
        select(m.Note)
        .where(m.Note.organization_id == user.organization_id, m.Note.player_id == player_id)
        .order_by(m.Note.created_at.desc())
    )
    return [_note_out(db, n) for n in notes]


@router.post("/players/{player_id}/notes", status_code=status.HTTP_201_CREATED)
def create_note(player_id: int, body: NoteIn, db: DB, user: User) -> NoteOut:
    if db.get(m.Player, player_id) is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Giocatore non trovato.")
    note = m.Note(
        organization_id=user.organization_id,
        player_id=player_id,
        author_id=user.id,
        body=body.body,
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return _note_out(db, note)


def _own_note(db: DB, user: m.AppUser, note_id: int) -> m.Note:
    note = db.get(m.Note, note_id)
    if note is None or note.organization_id != user.organization_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nota non trovata.")
    if note.author_id != user.id and user.role not in ("org_admin", "platform_admin"):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Puoi modificare solo le tue note.")
    return note


@router.patch("/notes/{note_id}")
def update_note(note_id: int, body: NoteIn, db: DB, user: User) -> NoteOut:
    note = _own_note(db, user, note_id)
    note.body = body.body
    db.commit()
    db.refresh(note)
    return _note_out(db, note)


@router.delete("/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(note_id: int, db: DB, user: User) -> None:
    db.delete(_own_note(db, user, note_id))
    db.commit()
