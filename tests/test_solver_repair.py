"""Lexicographic objective, minimum-correction-set repair, strict mode, statistics, gold template."""
from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from kgdiet.compiler import compile_spec
from kgdiet.kg import KG
from kgdiet.model import SolveOptions, enumerate_mcs, plan
from kgdiet.spec import UserSpec
from kgdiet.stats import bootstrap_ci, holm, mcnemar_exact
from kgdiet.verify import Gold

ROOT = Path(__file__).resolve().parents[1]
FAST = SolveOptions(time_limit=10, stage3_time_limit=5)   # 2 s was enough for 77 foods; 351 foods need about 5 s for a first cost incumbent


@pytest.fixture(scope="module")
def kg():
    return KG.load()


def _spec(kg, name):
    return UserSpec.from_file(ROOT / "profiles" / f"{name}.json").resolve(kg)


def test_lexicographic_stages_recorded(kg):
    s = _spec(kg, "p07_t2dm_htn_treenut")
    p = plan(kg, compile_spec(kg, s), opts=FAST)
    assert p.status == "optimal"
    assert {"phi1", "phi2", "phi3"} <= set(p.stage_values)


def test_repair_matches_bruteforce_minimum(kg):
    s = _spec(kg, "p11_ckd3_high_protein_conflict")
    cm = compile_spec(kg, s)
    p = plan(kg, cm, opts=FAST)
    assert p.status == "infeasible_relaxed"
    ref = enumerate_mcs(kg, cm, max_k=2, opts=SolveOptions(gap=1.0, time_limit=5))
    assert len(p.correction_set) == ref["k"]
    assert sorted(p.correction_set) in ref["sets"]
    assert sorted(p.correction_set) in ref["preferred"]   # patient target relaxed before a guideline rule
    assert all({"group", "amount", "provenance"} <= set(r) for r in p.relaxations)


def test_strict_mode_returns_no_plan(kg):
    s = _spec(kg, "p11_ckd3_high_protein_conflict")
    p = plan(kg, compile_spec(kg, s), opts=SolveOptions(repair=False))
    assert p.status == "infeasible" and not p.servings


def test_exclusions_never_relaxed(kg):
    s = _spec(kg, "p11_ckd3_high_protein_conflict")
    raw = json.loads((ROOT / "profiles" / "p11_ckd3_high_protein_conflict.json").read_text())
    raw.update(allergies=["tree nuts"], id="p11_nuts")
    s = UserSpec.from_dict(raw).resolve(kg)
    cm = compile_spec(kg, s)
    p = plan(kg, cm, opts=FAST)
    assert not set(p.servings) & set(cm.exclusions)


def test_stats_helpers():
    assert mcnemar_exact(0, 0) == 1.0
    assert mcnemar_exact(0, 10) == pytest.approx(2 / 2 ** 10)
    adj = holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj["a"] == pytest.approx(0.03) and adj["c"] == pytest.approx(0.06) and adj["b"] == pytest.approx(0.06)
    m, lo, hi = bootstrap_ci([0, 0, 1, 1], n_boot=500)
    assert m == 0.5 and 0 <= lo <= m <= hi <= 1


def test_gold_reference_overrides_and_applicability(tmp_path, kg):
    """A combination row replaces the rows it names; applicability tests on sex and age are honoured."""
    fields = ["gold_id", "scope", "rank", "nutrient_id", "sense", "value", "unit", "basis", "applies",
              "overrides", "verified"]
    rows = [
        dict(gold_id="A", scope="ckd3", rank="disease", nutrient_id="protein_g", sense="max", value="0.5",
             unit="g", basis="per_kg", applies="", overrides="", verified="yes"),
        dict(gold_id="B", scope="ckd3+t2dm", rank="combination", nutrient_id="protein_g", sense="max",
             value="0.9", unit="g", basis="per_kg", applies="", overrides="A", verified="yes"),
        dict(gold_id="C", scope="t2dm", rank="disease", nutrient_id="fiber_g", sense="min", value="30",
             unit="g", basis="per_day", applies="sex=F", overrides="", verified="no"),
    ]
    qf = tmp_path / "gr.csv"
    with open(qf, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    g = Gold(mode="external", quant_file=qf)
    base = {"age": 50, "weight_kg": 60, "kcal_min": 1800, "kcal_max": 2000}
    s1 = UserSpec.from_dict({"id": "x", "sex": "F", "conditions": ["ckd"], **base}).resolve(kg)
    assert ("max", "protein_g", 30.0) in g.gold_rule_set(s1) and not g.is_interim(s1)
    s2 = UserSpec.from_dict({"id": "y", "sex": "M", "conditions": ["ckd", "t2dm"], **base}).resolve(kg)
    assert ("max", "protein_g", 54.0) in g.gold_rule_set(s2)
    assert not any(r[1] == "fiber_g" for r in g.gold_rule_set(s2))      # row C applies to women only
    s3 = UserSpec.from_dict({"id": "z", "sex": "F", "conditions": ["t2dm"], **base}).resolve(kg)
    assert g.is_interim(s3)                                               # row C is unverified


def test_selected_foods_are_served(kg):
    """A preferred food can only earn its reward when it is actually in the plan."""
    import kgdiet.model as M
    s = _spec(kg, "p03_tree_nut_allergy")
    cm = compile_spec(kg, s)
    p = plan(kg, cm, opts=SolveOptions(objective="weighted", pref_weight=5.0, time_limit=10))
    core = M.strict_core(kg, cm)
    names = {r.name for r in core.m.rows}
    assert any(n.startswith("LINKLO_") for n in names) and any(n.startswith("LINK_") for n in names)
    assert p.status == "optimal" and all(v > 0 for v in p.servings.values())


@pytest.mark.parametrize("backend", ["highs", "cbc", "cpsat"])
def test_exact_backends_agree_on_repair(kg, backend):
    """The same neutral model gives the same correction set on every exact back end."""
    s = _spec(kg, "p11_ckd3_high_protein_conflict")
    p = plan(kg, compile_spec(kg, s), opts=SolveOptions(solver=backend, time_limit=10, stage3_time_limit=2, threads=1))
    assert p.status == "infeasible_relaxed" and p.correction_set == ["user:protein_g:min"]
    ev = Gold(mode="external").evaluate(s, p.servings, p.intake)
    assert all("protein" in v for v in ev.semantic_violations)   # only the relaxed statement may be broken


def test_cpsat_rounding_is_conservative(kg):
    """A CP-SAT plan meets every original (unrounded) row of the neutral model."""
    import kgdiet.model as M
    from kgdiet.backends import SolverParams, solve
    s = _spec(kg, "p07_t2dm_htn_treenut")
    core = M.strict_core(kg, compile_spec(kg, s))
    r = solve(core.m, core.phi1(), SolverParams("cpsat", time_limit=10))
    assert r.status == "optimal"
    assert core.m.max_violation(r.values, rel=False) <= 1e-9


def test_jaya_plans_are_checked_not_trusted(kg):
    """Jaya returns either no plan or a plan; any plan it returns is scored by the independent checker."""
    s = _spec(kg, "p01_healthy_f")
    p = plan(kg, compile_spec(kg, s), opts=SolveOptions(solver="jaya", time_limit=5))
    assert p.status in ("optimal", "no_plan") and not p.proven_optimal

def test_repair_without_a_stage3_plan_is_not_proven(kg, monkeypatch):
    """A repair whose last stage ends without a solution is not 'all stages proven'."""
    import kgdiet.model as M
    calls = []

    def fake(core, objective, o, time_limit=None, gap=None):
        calls.append(1)
        return M.Result("no_plan") if len(calls) == 3 else real(core, objective, o, time_limit, gap)
    real = M._stage
    monkeypatch.setattr(M, "_stage", fake)
    s = _spec(kg, "p11_ckd3_high_protein_conflict")
    p = M.repair(kg, compile_spec(kg, s), SolveOptions(solver="highs", time_limit=30))
    assert p.status == "infeasible_relaxed"
    assert p.stage_proven == {"s1": True, "s2": True, "s3": False}
    assert not p.proven_optimal


def test_correction_set_names_what_the_plan_relaxes(kg):
    """The reported set is the relaxed set, also when a later stage switches between sets of equal size."""
    from kgdiet.model import relaxed_groups
    s = UserSpec.from_file(ROOT / "profiles" / "v6" / "v6_091_T4-G.json").resolve(kg)
    cm = compile_spec(kg, s)
    p = plan(kg, cm, opts=FAST)
    assert p.status == "infeasible_relaxed"
    assert p.correction_set == sorted({r["group"] for r in p.relaxations})
    assert p.correction_set == relaxed_groups(kg, cm, p.servings)
