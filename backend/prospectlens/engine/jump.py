"""Lente D — Dopo il salto: giocatori acquistati da una squadra di categoria superiore
(Serie C -> B o A, Serie B -> A) e il loro andamento rispetto alle attese.

Un salto c'è tra due stagioni consecutive t e t+1 quando la competizione principale sale di
categoria e la squadra è diversa. Chi sale con la propria squadra promossa non conta.

Attesa: mantenere l'Indice talento, cioè lo scarto tra Livello e Livello atteso per l'età
(`talent_resid`) della stagione prima del salto. Per ogni stagione dopo il salto:
    scarto = talent_resid(stagione) - talent_resid(t)
Positivo = meglio delle attese. Il Livello è già corretto per la forza della lega, quindi
il confronto vale anche dopo il cambio di categoria.

Anche i trasferimenti, quando ci sono, servono solo a dire se il salto è un prestito o un
acquisto; il salto si riconosce dalle stagioni, così vale anche senza dati di mercato.
"""

from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from prospectlens.config import SportConfig
from prospectlens.engine.basics import ecdf_pct


def loan_flags(ps: pd.DataFrame, transfers: pd.DataFrame) -> pd.Series:
    """1 se l'ultimo trasferimento del giocatore prima di fine gennaio della stagione è un
    prestito, 0 se è altro, vuoto se non abbiamo trasferimenti per lui (non si inventa 0)."""
    out = pd.Series(np.nan, index=ps.index)
    if transfers.empty:
        return out
    by_player = {pid: g.sort_values("on_date") for pid, g in transfers.groupby("player_id")}
    for i, r in ps.iterrows():
        g = by_player.get(r["player_id"])
        if g is None:
            continue
        before = g[g["on_date"] <= date(int(r["season_year"]) + 1, 1, 31)]
        if not before.empty:
            out[i] = float(before.iloc[-1]["type"] == "loan")
    return out


def jump_lens(ps: pd.DataFrame, cfg: SportConfig, transfers: pd.DataFrame) -> pd.DataFrame:
    """Una riga per ogni giocatore-stagione dopo un salto (fino al salto successivo), con
    status, raw (scarto), reliability e components come le altre lenti."""
    p = cfg.engine.jump
    min_minutes = cfg.thresholds.min_minutes_sample
    rows = ps.sort_values("season_year")
    by_player = {pid: g for pid, g in rows.groupby("player_id")}
    tr_by_player = (
        {pid: g for pid, g in transfers.groupby("player_id")} if not transfers.empty else {}
    )
    out: list[dict[str, Any]] = []
    for pid, g in by_player.items():
        recs = g.to_dict("records")
        jump: dict[str, Any] | None = None
        for prev, cur in zip([None, *recs[:-1]], recs, strict=True):
            if prev is not None and _is_jump(prev, cur, p.eligible_from_levels):
                jump = {"before": prev, "at": cur}
            if jump is None:
                continue
            before = jump["before"]
            resid0 = before["talent_resid"]
            row = {"player_id": pid, "season_id": cur["season_id"], "macro": cur["macro"]}
            comps: dict[str, Any] = {
                "from_competition_id": int(before["competition_id"]),
                "to_competition_id": int(jump["at"]["competition_id"]),
                "jump_season": int(jump["at"]["season_year"]),
                "seasons_since_jump": int(cur["season_year"] - jump["at"]["season_year"]),
                "talent_before": _round(before["talent_index"]),
                "talent_now": _round(cur["talent_index"]),
                "minutes": int(cur["minutes"]),
                "minutes_share": _round(cur["minutes_share"], 3),
                "transfer_type": _transfer_type(
                    tr_by_player.get(pid), int(jump["at"]["season_year"])
                ),
                "path": [
                    {
                        "season_year": int(r["season_year"]),
                        "level": _round(r["level"], 3),
                        # Livello che avrebbe mantenendo lo scarto dall'atteso di prima del salto
                        "expected": _round(r["expected_level"] + resid0, 3),
                    }
                    for r in recs
                    if r["season_year"] <= cur["season_year"]
                    and r["season_year"] >= before["season_year"]
                ],
            }
            delta = cur["talent_resid"] - resid0
            if not (np.isfinite(resid0) and np.isfinite(delta)):
                out.append(row | {"status": "insufficient_history", "reliability": "low",
                                  "raw": np.nan, "components": comps})  # fmt: skip
                continue
            comps["delta"] = round(float(delta), 3)
            comps["verdict"] = (
                "minuti insufficienti"
                if cur["minutes"] < min_minutes
                else "sopra le attese"
                if delta >= p.tolerance
                else "sotto le attese"
                if delta <= -p.tolerance
                else "in linea"
            )
            out.append(
                row
                | {
                    "status": "ok",
                    "reliability": "medium" if cur["valid"] else "low",
                    "raw": float(delta),
                    "components": comps,
                }
            )
    df = pd.DataFrame(
        out,
        columns=["player_id", "season_id", "macro", "status", "reliability", "raw", "components"],
    )
    # punteggio: percentile dello scarto tra chi ha fatto un salto, stesso ruolo e stagione
    df["score"] = np.nan
    ok = df["status"] == "ok"
    for _, idx in df[ok].groupby(["season_id", "macro"]).groups.items():
        df.loc[idx, "score"] = ecdf_pct(df.loc[idx, "raw"], df.loc[idx, "raw"])
    df["ci_low"] = df["ci_high"] = np.nan
    return df


def _is_jump(prev: dict[str, Any], cur: dict[str, Any], eligible: list[int]) -> bool:
    return bool(
        cur["season_year"] - prev["season_year"] == 1
        and prev["comp_level"] in eligible
        and cur["comp_level"] < prev["comp_level"]
        and cur["team_id"] != prev["team_id"]
    )


def _transfer_type(g: pd.DataFrame | None, season_year: int) -> str | None:
    """Tipo del trasferimento che porta alla stagione del salto (estate o gennaio)."""
    if g is None:
        return None
    window = g[
        (g["on_date"] >= date(season_year, 5, 1)) & (g["on_date"] <= date(season_year + 1, 1, 31))
    ]
    return None if window.empty else str(window.sort_values("on_date").iloc[0]["type"])


def _round(v: Any, digits: int = 1) -> float | None:
    return round(float(v), digits) if v is not None and np.isfinite(v) else None
