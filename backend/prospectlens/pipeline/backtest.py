"""Backtest temporale delle lenti e del modello di salto di categoria.

Per ogni stagione t che ha una stagione successiva nei dati si ricalcola tutto (metriche,
forza delle leghe, curve d'età, lenti, modello) usando solo le stagioni fino a t, poi si
confrontano le previsioni con quello che è successo in t+1. Gli esiti (Livello e categoria
in t+1) vengono dal calcolo su tutti i dati.

Il report contiene solo valori aggregati: niente nomi di giocatori, perché i dati del
fornitore non vanno ripubblicati.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import brier_score_loss, roc_auc_score
from sqlalchemy import select
from sqlalchemy.orm import Session

from prospectlens.config import SportConfig
from prospectlens.db import models as m
from prospectlens.engine.lenses import growth_lens, longevity_lens
from prospectlens.engine.promotion import (
    fit_promotion,
    predict_promotion,
    promotion_labels,
    scorable,
)
from prospectlens.pipeline.compute import ENGINE_VERSION, load_stats, score_seasons

TOP_N = 20


@dataclass
class Binary:
    """Previsioni di un evento sì/no con il loro esito, da tutte le stagioni di prova."""

    name: str
    pred: list[float] = field(default_factory=list)
    base: list[float] = field(default_factory=list)  # riferimento semplice (es. Livello)
    y: list[int] = field(default_factory=list)
    fold: list[int] = field(default_factory=list)
    group: list[str] = field(default_factory=list)  # macro-ruolo, per l'AUC per ruolo

    def add(self, pred: pd.Series, base: pd.Series, y: pd.Series, t: int, group: pd.Series) -> None:
        ok = pred.notna() & base.notna() & y.notna()
        self.pred += pred[ok].astype(float).tolist()
        self.base += base[ok].astype(float).tolist()
        self.y += y[ok].astype(int).tolist()
        self.fold += [t] * int(ok.sum())
        self.group += group[ok].astype(str).tolist()

    def summary(self, probabilistic: bool) -> dict[str, Any]:
        y, p, b = np.array(self.y), np.array(self.pred), np.array(self.base)
        out: dict[str, Any] = {"n": len(y), "positives": int(y.sum()) if len(y) else 0}
        if len(y) == 0 or len(set(y)) < 2:
            return out
        out["auc"] = float(roc_auc_score(y, p))
        out["auc_base"] = float(roc_auc_score(y, b))
        out["base_rate"] = float(y.mean())
        if probabilistic:
            out["brier"] = float(brier_score_loss(y, p))
            out["brier_base_rate"] = float(brier_score_loss(y, np.full(len(y), y.mean())))
            q = pd.qcut(p, q=min(5, len(set(p))), duplicates="drop")
            cal = pd.DataFrame({"bin": q, "p": p, "y": y}).groupby("bin", observed=True)
            out["calibration"] = [
                {"pred": float(g["p"].mean()), "obs": float(g["y"].mean()), "n": len(g)}
                for _, g in cal
            ]
        # top-N per stagione: quanti esiti positivi tra i primi N, contro il tasso medio
        hits, n_top = 0, 0
        for t in sorted(set(self.fold)):
            idx = [i for i, f in enumerate(self.fold) if f == t]
            top = sorted(idx, key=lambda i: -p[i])[:TOP_N]
            hits += int(y[top].sum())
            n_top += len(top)
        out["top_rate"] = hits / n_top if n_top else None
        g = np.array(self.group)
        out["by_group"] = {}
        for name in sorted(set(self.group)):
            sel = g == name
            row: dict[str, Any] = {"n": int(sel.sum()), "positives": int(y[sel].sum())}
            if row["positives"] >= 5 and row["n"] - row["positives"] >= 5:
                row["auc"] = float(roc_auc_score(y[sel], p[sel]))
                row["auc_base"] = float(roc_auc_score(y[sel], b[sel]))
            out["by_group"][name] = row
        return out


def _outcomes(full: pd.DataFrame, medium: float) -> pd.DataFrame:
    """Esiti in t+1 dal calcolo su tutti i dati, per (giocatore, stagione t)."""
    nxt = full[["player_id", "season_year", "level", "level_pct", "valid"]].rename(
        columns={"level": "level_next", "level_pct": "level_pct_next", "valid": "valid_next"}
    )
    nxt["season_year"] -= 1
    out = full[["player_id", "season_year", "level"]].merge(
        nxt, on=["player_id", "season_year"], how="left"
    )
    out["promoted"] = promotion_labels(full).to_numpy()
    out["delta_level"] = out["level_next"] - out["level"]
    observed = out["valid_next"].notna()
    above = out["valid_next"].fillna(False).astype(bool) & (out["level_pct_next"] >= medium)
    out["above_next"] = above.astype(float).where(observed)
    return out.drop(columns=["level"])


def run_backtest(session: Session, sport_id: int, cfg: SportConfig) -> dict[str, Any]:
    rows_all = load_stats(session, sport_id, cfg)
    admin_q = select(m.LeagueStrength.competition_id, m.LeagueStrength.coefficient).where(
        m.LeagueStrength.source == "admin"
    )
    admin = {int(c): float(v) for c, v in session.execute(admin_q).all()}
    _, full, _, _ = score_seasons(rows_all.copy(), cfg, admin)
    medium = (cfg.goal("longevity").thresholds_percentile or {}).get("medium", 50)
    outcomes = _outcomes(full, medium)

    # lente C: l'esito osservabile è una stagione, quindi si valuta la probabilità a un passo
    one_step = cfg.model_copy(
        update={
            "goals": [
                g.model_copy(update={"horizon_seasons": 1}) if g.code == "longevity" else g
                for g in cfg.goals
            ]
        }
    )
    promo = Binary("lente A: salto di categoria cambiando squadra")
    longevity = Binary("lente C e sopra soglia la stagione dopo")
    growth_delta: list[tuple[float, float, float]] = []  # (punteggio, Livello t, delta)
    years = sorted(full["season_year"].unique())
    folds = []
    for t in years[1:-1]:  # serve almeno una stagione prima (addestramento) e una dopo (esito)
        _, ps_t, _, curves_t = score_seasons(
            rows_all[rows_all["season_year"] <= t].copy(), cfg, admin
        )
        cur = ps_t[ps_t["season_year"] == t].merge(
            outcomes, on=["player_id", "season_year"], how="left"
        )
        cur.index = ps_t.index[ps_t["season_year"] == t]
        folds.append(int(t))

        model = fit_promotion(ps_t, promotion_labels(ps_t), cfg)
        if model is not None:
            pred = pd.Series(np.nan, index=cur.index)
            ok = scorable(cur)
            pred[ok] = predict_promotion(model, cur[ok], cfg)
            promo.add(pred, cur["level"], cur["promoted"], int(t), cur["macro"])

        g = growth_lens(ps_t, curves_t, cfg)
        g = g[(g["status"] == "ok") & g["season_id"].isin(cur["season_id"])]
        gm = cur.merge(g[["player_id", "raw"]], on="player_id", how="inner")
        both = gm[
            gm["delta_level"].notna() & gm["valid"] & gm["valid_next"].fillna(False).astype(bool)
        ]
        growth_delta += list(zip(both["raw"], both["level"], both["delta_level"], strict=True))

        lon = longevity_lens(ps_t, one_step)
        lon = lon[(lon["status"] == "ok") & lon["season_id"].isin(cur["season_id"])]
        lm = cur.merge(lon[["player_id", "raw"]], on="player_id", how="inner")
        longevity.add(lm["raw"] / 100, lm["level_pct"], lm["above_next"], int(t), lm["macro"])

    gd = pd.DataFrame(growth_delta, columns=["score", "level", "delta"])
    growth_stats: dict[str, Any] = {"n": len(gd)}
    if len(gd) >= 30:
        growth_stats["spearman"] = float(gd["score"].corr(gd["delta"], method="spearman"))
        # riferimento: il solo Livello (chi è basso tende a risalire per regressione alla media)
        growth_stats["spearman_base"] = float((-gd["level"]).corr(gd["delta"], method="spearman"))

    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="minutes"),
        "engine_version": ENGINE_VERSION,
        "data": _describe(full),
        "folds": folds,
        "promotion": promo.summary(probabilistic=True),
        "team_promotions": _team_promotions(full),
        "growth_delta": growth_stats,
        "longevity": longevity.summary(probabilistic=True),
        "impact_stability": _impact_stability(session),
    }


def _team_promotions(full: pd.DataFrame) -> dict[str, int]:
    """Salti di categoria con la propria squadra (esclusi dall'etichetta) e cambiando squadra."""
    nxt = full[["player_id", "season_year", "comp_level", "team_id"]].copy()
    nxt["season_year"] -= 1
    m = full[["player_id", "season_year", "comp_level", "team_id"]].merge(
        nxt, on=["player_id", "season_year"], suffixes=("", "_next")
    )
    up = m[m["comp_level_next"] < m["comp_level"]]
    same = int((up["team_id"] == up["team_id_next"]).sum())
    return {"same_team": same, "other_team": len(up) - same}


def _describe(full: pd.DataFrame) -> list[dict[str, Any]]:
    d = full.groupby(["season_year", "comp_level"]).agg(
        rows=("player_id", "size"), valid=("valid", "sum"), sources=("source", "first")
    )
    return [
        {
            "season": int(s),
            "level": int(lv),
            "rows": int(r.rows),
            "valid": int(r.valid),
            "source": r.sources,
        }
        for (s, lv), r in d.iterrows()
    ]


def _impact_stability(session: Session) -> dict[str, Any]:
    """Lente B: correlazione dei punteggi dello stesso giocatore in stagioni consecutive."""
    q = (
        select(m.PlayerGoalScore.player_id, m.Season.start_date, m.PlayerGoalScore.score)
        .join(m.Season, m.Season.id == m.PlayerGoalScore.season_id)
        .where(
            m.PlayerGoalScore.goal_code == "impact",
            m.PlayerGoalScore.status == "ok",
            m.PlayerGoalScore.model_version == ENGINE_VERSION,
        )
    )
    df = pd.DataFrame(session.execute(q).all(), columns=["player_id", "start", "score"])
    if df.empty:
        return {"n": 0}
    df["year"] = pd.to_datetime(df["start"]).dt.year
    nxt = df.assign(year=df["year"] - 1)
    pairs = df.merge(nxt, on=["player_id", "year"], suffixes=("", "_next"))
    out: dict[str, Any] = {"n": len(pairs), "seasons": int(df["year"].nunique())}
    if len(pairs) >= 30:
        out["spearman"] = float(pairs["score"].corr(pairs["score_next"], method="spearman"))
    return out


# --------------------------------------------------------------------------- report


def _f(v: Any, digits: int = 3) -> str:
    return "—" if v is None else f"{v:.{digits}f}".replace(".", ",")


def _pct(v: Any) -> str:
    return "—" if v is None else f"{100 * v:.1f}%".replace(".", ",")


def _binary_md(title: str, s: dict[str, Any], base_name: str, probabilistic: bool) -> list[str]:
    lines = [f"### {title}", ""]
    if "auc" not in s:
        return [
            *lines,
            f"Non misurabile: {s['n']} previsioni con esito, servono entrambi gli esiti.",
            "",
        ]
    lines += [
        "| Misura | Valore |",
        "|---|---|",
        f"| Previsioni con esito | {s['n']} (positivi {s['positives']}, "
        f"tasso {_pct(s['base_rate'])}) |",
        f"| AUC | {_f(s['auc'])} |",
        f"| AUC del riferimento ({base_name}) | {_f(s['auc_base'])} |",
    ]
    if probabilistic:
        lines += [
            f"| Brier | {_f(s['brier'])} |",
            f"| Brier del tasso medio (nessun modello) | {_f(s['brier_base_rate'])} |",
        ]
    lines += [f"| Positivi tra i primi {TOP_N} per stagione | {_pct(s['top_rate'])} |", ""]
    lines += [
        "Per ruolo (AUC solo con almeno 5 esiti di ogni tipo):",
        "",
        "| Ruolo | Righe | Positivi | AUC | AUC riferimento |",
        "|---|---|---|---|---|",
        *[
            f"| {k} | {v['n']} | {v['positives']} | {_f(v.get('auc'))} | {_f(v.get('auc_base'))} |"
            for k, v in s["by_group"].items()
        ],
        "",
    ]
    if probabilistic and s.get("calibration"):
        lines += [
            "Calibrazione (fasce di probabilità prevista):",
            "",
            "| Prevista | Osservata | Righe |",
            "|---|---|---|",
        ]
        lines += [f"| {_pct(c['pred'])} | {_pct(c['obs'])} | {c['n']} |" for c in s["calibration"]]
        lines.append("")
    return lines


def write_report(result: dict[str, Any], path: Path, dataset: str) -> None:
    r = result
    lines = [
        "# Report dei modelli",
        "",
        f"Generato il {r['generated_at'][:10]} da `prospectlens backtest` sui dati: **{dataset}**.",
        f"Versione del motore: `{r['engine_version']}`. Formule in [metrics.md](metrics.md).",
        "",
        "Validazione temporale: per ogni stagione di prova t si ricalcola tutto con le sole",
        "stagioni fino a t e si confronta con quello che succede in t+1. "
        f"Stagioni di prova: {', '.join(str(f) for f in r['folds']) or 'nessuna'}.",
        "Il report contiene solo valori aggregati, nessun nome di giocatore.",
        "",
        "Come leggere: **AUC** 0,5 = a caso, 1 = perfetto; si confronta con un riferimento",
        "semplice. **Brier** più basso è meglio; si confronta con il tasso medio senza modello.",
        "",
        "## Dati",
        "",
        "| Stagione | Categoria (livello) | Giocatori-stagione | Stagioni valide | Fonte |",
        "|---|---|---|---|---|",
        *[
            f"| {d['season']} | {d['level']} | {d['rows']} | {d['valid']} | {d['source']} |"
            for d in r["data"]
        ],
        "",
        "## Risultati",
        "",
        *_binary_md(
            "Lente A: salto di categoria cambiando squadra", r["promotion"], "solo Livello", True
        ),
        f"Salti di categoria osservati: {r['team_promotions']['other_team']} cambiando squadra, "
        f"{r['team_promotions']['same_team']} con la propria squadra promossa (esclusi:",
        "dipendono dalla squadra, non dal giocatore).",
        "",
        "### Pendenza del Livello (solo descrittiva)",
        "",
        "Perché la lente A non usa la pendenza del Livello: correlazione tra pendenza fino a t",
        "e variazione del Livello da t a t+1.",
        "",
    ]
    g = r["growth_delta"]
    if "spearman" in g:
        lines += [
            "Correlazione di Spearman tra pendenza e variazione del Livello: "
            f"**{_f(g['spearman'])}**",
            f"su {g['n']} giocatori con due stagioni valide consecutive. Riferimento (solo Livello",
            f"basso, per la regressione alla media): {_f(g['spearman_base'])}.",
            "",
        ]
    else:
        lines += [f"Non misurabile: {g['n']} coppie di stagioni valide consecutive.", ""]
    lines += _binary_md(
        "Lente C: probabilità a un passo di stare sopra soglia", r["longevity"], "percentile", True
    )
    imp = r["impact_stability"]
    lines += ["### Lente B: stabilità tra stagioni", ""]
    if "spearman" in imp:
        lines += [
            f"Correlazione di Spearman tra stagioni consecutive: **{_f(imp['spearman'])}** "
            f"su {imp['n']} coppie.",
            "",
        ]
    else:
        lines += [
            f"Non misurabile: {imp['n']} coppie di stagioni consecutive con punteggio "
            f"(stagioni con la lente B: {imp.get('seasons', 0)}).",
            "",
        ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
