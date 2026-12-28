"""Every drug in the KG: AVOID rules remove foods, ADVISES rules are reported and change nothing else."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from kgdiet.compiler import compile_spec
from kgdiet.kg import KG
from kgdiet.spec import UserSpec
from kgdiet.verify import Gold

ROOT = Path(__file__).resolve().parents[1]


def _rows(name: str) -> list[dict]:
    with open(ROOT / "data" / name, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


DRUGS = [r["drug_id"] for r in _rows("drugs.csv")]
RULES = _rows("drug_rules.csv")


@pytest.fixture(scope="module")
def kg():
    return KG.load()


@pytest.fixture(scope="module")
def gold():
    return Gold(mode="external")


def _spec(kg, drugs):
    raw = json.loads((ROOT / "profiles" / "p01_healthy_f.json").read_text(encoding="utf-8"))
    return UserSpec.from_dict({**raw, "drugs": drugs}).resolve(kg)


@pytest.mark.parametrize("drug", DRUGS)
def test_drug_rules(kg, gold, drug):
    base = compile_spec(kg, _spec(kg, []))
    spec = _spec(kg, [drug])
    cm = compile_spec(kg, spec)
    mine = [r for r in RULES if r["drug_id"] == drug]

    # AVOID: exactly the foods the independent reference forbids are gone, so no solver can serve one
    forbidden = {g.target for g in gold.gold_rules(spec) if g.kind == "exclude"}
    removed = set(base.allowed_foods) - set(cm.allowed_foods)
    assert {f.split(":", 1)[-1] for f in removed} == {f.split(":", 1)[-1] for f in forbidden}
    assert bool(removed) == any(r["rule_type"] == "AVOID" for r in mine)

    # ADVISES: every statement reaches the user, and none of them changes a limit, a goal or a preference
    assert {r["rule_id"] for r in mine if r["rule_type"] == "ADVISES"} <= {a.get("rule_id") for a in cm.advice}
    assert (len(cm.bounds), len(cm.ratios), len(cm.goals), len(cm.soft_avoid)) == (
        len(base.bounds), len(base.ratios), len(base.goals), len(base.soft_avoid))
