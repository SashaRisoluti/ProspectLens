"""Salto di categoria: probabilità che la stagione dopo il giocatore giochi, come
competizione principale, in una categoria superiore.

Etichetta della riga (giocatore, stagione t):
- 1 se in t+1 la competizione principale ha livello più alto (numero più basso);
- 0 se in t+1 gioca nella stessa categoria o in una inferiore;
- non osservabile (esclusa) se in t+1 il giocatore non compare nei dati, oppure se nei dati
  di t+1 non c'è nessuna categoria superiore alla sua (es. Serie B senza Serie A).

Modello: regressione logistica su età, Livello, percentile, Indice talento, quota minuti,
categoria e ruolo. Semplice e leggibile; con poche migliaia di righe un modello più
complesso non avrebbe dati per imparare di più.
"""

from typing import Any

import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from prospectlens.config import SportConfig


def promotion_labels(ps: pd.DataFrame) -> pd.Series:
    """ps: una riga per giocatore e stagione con player_id, season_year, comp_level."""
    cur = ps[["player_id", "season_year", "comp_level"]]
    nxt = cur.assign(season_year=cur["season_year"] - 1).rename(columns={"comp_level": "next"})
    merged = cur.merge(nxt, on=["player_id", "season_year"], how="left")
    merged.index = ps.index
    best_next = (ps["season_year"] + 1).map(ps.groupby("season_year")["comp_level"].min())
    observable = merged["next"].notna() & (best_next < ps["comp_level"])
    return (merged["next"] < ps["comp_level"]).astype(float).where(observable)


def _matrix(ps: pd.DataFrame, macros: list[str]) -> pd.DataFrame:
    x = pd.DataFrame(
        {
            "age": ps["age"],
            "age2": ps["age"] ** 2,
            "level": ps["level"],
            "level_pct": ps["level_pct"] / 100,
            "talent": ps["talent_index"] / 100,
            "minutes_share": ps["minutes_share"],
            "valid": ps["valid"].astype(float),
            "comp_level": ps["comp_level"].astype(float),
        },
        index=ps.index,
    )
    for m in macros:
        x[f"macro_{m}"] = (ps["macro"] == m).astype(float)
    return x


def usable(ps: pd.DataFrame) -> pd.Series:
    return ps["level"].notna() & ps["age"].notna()


def scorable(ps: pd.DataFrame) -> pd.Series:
    """Righe a cui si mostra la probabilità: serve un Livello con almeno una metrica di
    prestazione. Un portiere di Serie C ha solo minuti e cartellini: il backtest mostra che
    per lui il modello non fa meglio del solo Livello (docs/model-report.md)."""
    perf = ps["level_perf_n"] > 0 if "level_perf_n" in ps else True
    return usable(ps) & perf


def fit_promotion(ps: pd.DataFrame, y: pd.Series, cfg: SportConfig) -> Any | None:
    """Addestra sulle righe con etichetta. None se i dati non bastano."""
    p = cfg.engine.promotion
    train = usable(ps) & y.notna()
    if train.sum() < p.min_train_rows or y[train].sum() < p.min_positives:
        return None
    model = make_pipeline(
        SimpleImputer(strategy="median"),
        StandardScaler(),
        LogisticRegression(C=p.regularization_c, max_iter=1000),
    )
    return model.fit(_matrix(ps[train], sorted(cfg.age_curves)), y[train].astype(int))


def predict_promotion(model: Any, ps: pd.DataFrame, cfg: SportConfig) -> np.ndarray:
    return np.asarray(model.predict_proba(_matrix(ps, sorted(cfg.age_curves)))[:, 1])


def promotion_probabilities(ps: pd.DataFrame, cfg: SportConfig) -> pd.Series:
    """Probabilità per ogni riga che ha una categoria superiore nei dati; altrove vuota
    (non un numero inventato)."""
    out = pd.Series(np.nan, index=ps.index)
    model = fit_promotion(ps, promotion_labels(ps), cfg)
    if model is None:
        return out
    target = scorable(ps) & (ps["comp_level"] > ps["comp_level"].min())
    if target.any():
        out[target] = predict_promotion(model, ps[target], cfg)
    return out
