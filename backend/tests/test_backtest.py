"""Backtest sui dati mock `tiny`: la pipeline gira e il report si scrive."""

from pathlib import Path

from sqlalchemy.orm import Session

from prospectlens.config import SportConfig
from prospectlens.pipeline.backtest import run_backtest, write_report
from prospectlens.pipeline.compute import compute
from prospectlens.pipeline.importer import import_provider
from prospectlens.pipeline.sync_config import sync_config
from prospectlens.providers.mock import MockProvider


def test_backtest_on_mock(db: Session, cfg: SportConfig, tmp_path: Path) -> None:
    th = cfg.thresholds.model_copy(update={"valid_season_minutes": 450, "min_minutes_sample": 200})
    promo = cfg.engine.promotion.model_copy(update={"min_train_rows": 20, "min_positives": 2})
    cfg = cfg.model_copy(
        update={"thresholds": th, "engine": cfg.engine.model_copy(update={"promotion": promo})}
    )
    sport_id = sync_config(db, cfg)
    import_provider(db, MockProvider(cfg, "tiny", seed=7), sport_id)
    compute(db, sport_id, cfg)
    result = run_backtest(db, sport_id, cfg)

    assert len(result["folds"]) == 1  # 3 stagioni: una sola stagione di prova (la centrale)
    assert result["data"] and all(d["source"] == "mock" for d in result["data"])
    assert set(result["team_promotions"]) == {"same_team", "other_team"}
    for key in ("promotion", "longevity"):
        s = result[key]
        assert s["n"] > 0, key
        if "auc" in s:
            assert 0 <= s["auc"] <= 1
    assert result["impact_stability"]["n"] > 0  # i mock hanno formazioni in più stagioni

    out = tmp_path / "report.md"
    write_report(result, out, "mock tiny")
    text = out.read_text()
    assert "# Report dei modelli" in text and "mock tiny" in text
