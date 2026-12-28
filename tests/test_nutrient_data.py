"""Every nutrient with a DRI target has food data, and the KG loads it.

Guards against the v6 zinc defect: zinc_mg was added to nutrients.csv and dri.csv but not to
foods.csv or NUTRIENT_COLUMNS, so every plan had 0 mg zinc and a 100 % zinc shortfall.
"""
from __future__ import annotations

import csv
from pathlib import Path

from kgdiet.kg import KG, NUTRIENT_COLUMNS

DATA = Path(__file__).resolve().parents[1] / "data"


def _rows(name: str) -> list[dict]:
    with open(DATA / name, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def _dri_nutrients() -> set[str]:
    return {r["nutrient_id"] for r in _rows("dri.csv") if r.get("rda") or r.get("ul")}


def test_every_dri_nutrient_has_a_food_column():
    columns = set(_rows("foods.csv")[0])
    assert sorted(_dri_nutrients() - columns) == []


def test_every_dri_nutrient_is_loaded():
    assert sorted(_dri_nutrients() - set(NUTRIENT_COLUMNS)) == []


def test_every_dri_nutrient_is_present_in_some_food():
    kg = KG.load()
    foods = [r["food_id"] for r in _rows("foods.csv")]
    for n in sorted(_dri_nutrients()):
        total = sum(kg.food_nutrients(f"Food:{f}").get(n, 0.0) for f in foods)
        assert total > 0, f"{n}: no food contains it"


def test_every_food_nutrient_has_provenance():
    have = {(r["food_id"], r["nutrient_id"]) for r in _rows("nutrient_provenance.csv")}
    missing = [(r["food_id"], n) for r in _rows("foods.csv") for n in NUTRIENT_COLUMNS if (r["food_id"], n) not in have]
    assert missing == []
