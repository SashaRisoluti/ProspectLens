"""Report PDF: template HTML (Jinja2) resi con WeasyPrint. Grafici come SVG generati qui."""

import math
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from jinja2 import Environment, FileSystemLoader, select_autoescape
from markupsafe import Markup

from prospectlens.config import SportConfig

_env = Environment(
    loader=FileSystemLoader(Path(__file__).parent / "templates"),
    autoescape=select_autoescape(["html"]),
)
FOOTER = (
    "Dati del fornitore, solo per uso interno del club. I punteggi sono stime con un grado di "
    "affidabilità: vanno letti insieme alla legenda e verificati con l'osservazione."
)


def radar_svg(points: list[tuple[str, float]], size: int = 260) -> Markup:
    """Radar dei percentili (0-100) con la mediana a 50 tratteggiata. Servono almeno 3 assi."""
    n = len(points)
    if n < 3:
        return Markup("")
    c, r = size / 2, size / 2 - 42

    def xy(i: int, v: float) -> str:
        a = -math.pi / 2 + 2 * math.pi * i / n
        return f"{c + r * v / 100 * math.cos(a):.1f},{c + r * v / 100 * math.sin(a):.1f}"

    def ring(v: float) -> str:
        return " ".join(xy(i, v) for i in range(n))

    labels = "".join(
        f'<text x="{c + (r + 8) * math.cos(-math.pi / 2 + 2 * math.pi * i / n):.1f}" '
        f'y="{c + (r + 8) * math.sin(-math.pi / 2 + 2 * math.pi * i / n):.1f}" font-size="8" '
        f'text-anchor="middle">{Markup.escape(name)}</text>'
        for i, (name, _) in enumerate(points)
    )
    return Markup(
        f'<svg width="{size}" height="{size}" viewBox="0 0 {size} {size}">'
        f'<polygon points="{ring(100)}" fill="none" stroke="#cbd5e1"/>'
        f'<polygon points="{ring(50)}" fill="none" stroke="#64748b" stroke-dasharray="3 3"/>'
        f'<polygon points="{" ".join(xy(i, v) for i, (_, v) in enumerate(points))}" '
        f'fill="#60a5fa" fill-opacity="0.45" stroke="#2563eb"/>{labels}</svg>'
    )


def _pdf(template: str, **ctx: Any) -> bytes:
    from weasyprint import HTML  # import tardivo: richiede librerie di sistema (pango)

    html = _env.get_template(template).render(
        generated=datetime.now(UTC).strftime("%d/%m/%Y"), footer=FOOTER, radar_svg=radar_svg, **ctx
    )
    return bytes(HTML(string=html).write_pdf())


def player_pdf(profile: Any, season_idx: int, notes: list[Any], cfg: SportConfig) -> bytes:
    season = profile.seasons[season_idx]
    metrics = [
        (m, season.metrics.get(m.code))
        for m in cfg.metrics
        if season.row.macro and season.row.macro in m.roles
    ]
    return _pdf(
        "player.html",
        p=profile,
        s=season,
        goals=cfg.goals,
        metrics=metrics,
        notes=notes,
        rel=cfg.reliability_levels,
        names={m.code: m.name_it for m in cfg.metrics},
    )


def shortlist_pdf(detail: Any, cfg: SportConfig) -> bytes:
    return _pdf("shortlist.html", sl=detail, goals=cfg.goals, rel=cfg.reliability_levels)
