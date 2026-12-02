"""Funzioni pure dello script di verifica di Highlightly (nessuna chiamata di rete)."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "highlightly_check", Path(__file__).resolve().parents[2] / "scripts" / "highlightly_check.py"
)
assert spec and spec.loader
hc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hc)


def test_dates_are_day_first() -> None:
    assert hc.parse_date("17/06/1995") == "1995-06-17"
    assert hc.parse_date("1995-06-17") is None and hc.parse_date(None) is None


def test_name_matching_ignores_order_and_accents() -> None:
    assert hc.name_key("Mattéo Tramoni", "2000-01-02") == hc.name_key(
        "tramoni matteo", "2000-01-02"
    )
    assert hc.name_key("Mario Rossi", None) is None


def test_targets_and_list_responses() -> None:
    names = [
        "Serie A",
        "Serie A Women",
        "Serie B",
        "Serie C - Promotion - Play-offs",
        "Super Cup Primavera",
    ]
    leagues = [{"id": i, "name": n} for i, n in enumerate(names)]
    t = hc.pick_targets(leagues)
    assert [x["id"] for x in t["Serie A"]] == [0] and [x["id"] for x in t["Primavera"]] == [4]
    assert hc.first([{"id": 1}]) == {"id": 1} and hc.first([]) == {}
