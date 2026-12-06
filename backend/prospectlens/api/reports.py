"""Report PDF del profilo di un giocatore e di una shortlist."""

import re

from fastapi import APIRouter, HTTPException, Response, status

from prospectlens.api.deps import DB, Cfg, User
from prospectlens.api.lists import get_shortlist, list_notes
from prospectlens.api.players import profile
from prospectlens.reports import player_pdf, shortlist_pdf

router = APIRouter(prefix="/api", tags=["report"])


def _pdf(content: bytes, name: str) -> Response:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "report"
    return Response(
        content,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{slug}.pdf"'},
    )


@router.get("/players/{player_id}/report.pdf")
def player_report(
    player_id: int, db: DB, cfg: Cfg, user: User, season: str | None = None
) -> Response:
    prof = profile(player_id, db, user)
    if not prof.seasons:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Nessuna stagione con dati per il report.")
    idx = next((i for i, s in enumerate(prof.seasons) if s.row.season_label == season), 0)
    notes = list_notes(player_id, db, user)
    return _pdf(player_pdf(prof, idx, notes, cfg), prof.name)


@router.get("/shortlists/{shortlist_id}/report.pdf")
def shortlist_report(shortlist_id: int, db: DB, cfg: Cfg, user: User) -> Response:
    detail = get_shortlist(shortlist_id, db, user)
    return _pdf(shortlist_pdf(detail, cfg), detail.name)
