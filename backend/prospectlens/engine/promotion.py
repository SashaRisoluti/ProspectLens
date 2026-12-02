"""Salto di categoria (lente A): probabilità che la stagione dopo il giocatore giochi in una
categoria superiore **con un'altra squadra**, cioè che un club di categoria superiore lo
prenda. È il segnale che interessa a chi fa scouting; il backtest lo valida.

Etichetta della riga (giocatore, stagione t):
- 1 se in t+1 la competizione principale ha livello più alto (numero più basso) e la squadra
  è diversa;
- 0 se in t+1 gioca nella stessa categoria o in una inferiore;
- esclusa se sale con la propria squadra promossa (dipende dalla squadra, non da lui), se in
  t+1 non compare nei dati, oppure se nei dati di t+1 non c'è nessuna categoria superiore
  alla sua (es. Serie B senza Serie A).

Modello: regressione logistica su età, Livello, percentile, Indice talento, quota minuti,
categoria, ruolo e forza della squadra (punti a partita, posizione in classifica). Su ~1.100
righe di addestramento un modello non lineare (gradient boosting) non ha fatto meglio.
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
    """ps: una riga per giocatore e stagione con player_id, season_year, comp_level e, se
    disponibile, team_id (senza team_id ogni salto conta, anche con la propria squadra)."""
    cols = ["player_id", "season_year", "comp_level"] + (["team_id"] if "team_id" in ps else [])
    cur = ps[cols]
    nxt = cur.assign(season_year=cur["season_year"] - 1).rename(
        columns={"comp_level": "next", "team_id": "team_next"}
    )
    merged = cur.merge(nxt, on=["player_id", "season_year"], how="left")
    merged.index = ps.index
    best_next = (ps["season_year"] + 1).map(ps.groupby("season_year")["comp_level"].min())
    observable = merged["next"].notna() & (best_next < ps["comp_level"])
    up = merged["next"] < ps["comp_level"]
    if "team_id" in ps:
        observable &= ~(up & (merged["team_next"] == ps["team_id"]))
    return up.astype(float).where(observable)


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
            "team_ppg": ps.get("team_ppg", np.nan),
            "team_rank": ps.get("team_rank", np.nan),
            # 1 = in prestito; vuoto se non abbiamo i trasferimenti (mediana nell'imputazione)
            "on_loan": ps.get("on_loan", np.nan),
        },
        index=ps.index,
    )
    for m in macros:
        x[f"macro_{m}"] = (ps["macro"] == m).astype(float)
    return x.astype(float)


def usable(ps: pd.DataFrame) -> pd.Series:
    return ps["level"].notna() & ps["age"].notna()


def scorable(ps: pd.DataFrame) -> pd.Series:
    """Righe a cui si mostra la probabilità: serve un Livello con almeno una metrica di
    prestazione. Un portiere di Serie C ha solo minuti e cartellini: il backtest mostra che
    per lui il modello non fa meglio del solo Livello (docs/model-report.md)."""
    perf = ps["level_perf_n"] > 0 if "level_perf_n" in ps else True
    return usable(ps) & perf


def _fit(x: pd.DataFrame, y: pd.Series, c: float) -> Any:
    model = make_pipeline(
        SimpleImputer(strategy="median", keep_empty_features=True),
        StandardScaler(),
        LogisticRegression(C=c, max_iter=1000),
    )
    return model.fit(x, y.astype(int))


def fit_promotion(ps: pd.DataFrame, y: pd.Series, cfg: SportConfig) -> Any | None:
    """Addestra sulle righe con etichetta. None se i dati non bastano."""
    p = cfg.engine.promotion
    train = usable(ps) & y.notna()
    if train.sum() < p.min_train_rows or y[train].sum() < p.min_positives:
        return None
    return _fit(_matrix(ps[train], sorted(cfg.age_curves)), y[train], p.regularization_c)


def predict_promotion(model: Any, ps: pd.DataFrame, cfg: SportConfig) -> np.ndarray:
    return np.asarray(model.predict_proba(_matrix(ps, sorted(cfg.age_curves)))[:, 1])


def promotion_scores(ps: pd.DataFrame, cfg: SportConfig) -> pd.DataFrame:
    """Probabilità e intervallo 5-95% (bootstrap sui giocatori) per ogni riga con una
    categoria superiore nei dati; altrove vuote, non numeri inventati."""
    p = cfg.engine.promotion
    out = pd.DataFrame(np.nan, index=ps.index, columns=["prob", "lo", "hi"])
    y = promotion_labels(ps)
    model = fit_promotion(ps, y, cfg)
    target = scorable(ps) & (ps["comp_level"] > ps["comp_level"].min())
    if model is None or not target.any():
        return out
    x_target = _matrix(ps[target], sorted(cfg.age_curves))
    out.loc[target, "prob"] = model.predict_proba(x_target)[:, 1]
    train = ps[usable(ps) & y.notna()]
    x_train = _matrix(train, sorted(cfg.age_curves))
    y_train = y[train.index]
    rng = np.random.default_rng(cfg.engine.seed)
    players = train["player_id"].unique()
    by_player = {pid: idx for pid, idx in train.groupby("player_id").groups.items()}
    draws = []
    for _ in range(p.bootstrap):
        idx = np.concatenate([by_player[pid] for pid in rng.choice(players, len(players))])
        if y_train.loc[idx].nunique() == 2:
            m = _fit(x_train.loc[idx], y_train.loc[idx], p.regularization_c)
            draws.append(m.predict_proba(x_target)[:, 1])
    if draws:
        out.loc[target, "lo"] = np.percentile(draws, 5, axis=0)
        out.loc[target, "hi"] = np.percentile(draws, 95, axis=0)
    return out


def promotion_probabilities(ps: pd.DataFrame, cfg: SportConfig) -> pd.Series:
    return promotion_scores(ps, cfg)["prob"]
