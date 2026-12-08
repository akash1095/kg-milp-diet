from pathlib import Path

import pytest

from kgdiet import CompileOptions, KG, UserSpec, compile_spec, plan
from kgdiet.spec import SpecError
from kgdiet.verify import Gold

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def kg():
    return KG.load()


def spec(kg, **kw):
    base = dict(id="t", age=40, sex="F", weight_kg=65, kcal_min=1800, kcal_max=2000)
    base.update(kw)
    return UserSpec.from_dict(base).resolve(kg)


def test_kg_counts(kg):
    s = kg.stats()
    assert s["nodes"]["Food"] == 77
    assert s["nodes"]["Condition"] == 8
    assert sum(1 for n in kg.ids("Allergen") if not kg.out(n, "SUBCLASS_OF")) == 5


def test_alias_resolution(kg):
    assert kg.resolve("Condition", "high blood pressure") == "Condition:hypertension"
    assert kg.resolve("Allergen", "tree nuts") == "Allergen:tree_nut"


def test_unknown_term_rejected(kg):
    with pytest.raises(SpecError):
        spec(kg, conditions=["scurvy"])


def test_tree_nut_hierarchy(kg):
    s = spec(kg, allergies=["tree nut"])
    full = compile_spec(kg, s)
    flat = compile_spec(kg, s, CompileOptions(hierarchy=False))
    names = {kg.name(f) for f in full.exclusions}
    assert {"Almonds", "Cashews", "Walnuts"} <= names
    assert not flat.exclusions  # no food is tagged with the parent allergen directly


def test_jain_excludes_roots_and_animals_keeps_dairy(kg):
    cm = compile_spec(kg, spec(kg, diets=["jain"]))
    ex = {kg.name(f) for f in cm.exclusions}
    assert {"Potato (baked with skin)", "Carrot (raw)", "Chicken breast (cooked)", "Egg (hard-boiled)"} <= ex
    assert "Milk (2% fat)" not in ex


def test_tightest_bound_and_provenance(kg):
    cm = compile_spec(kg, spec(kg, age=55, conditions=["t2dm", "hypertension"]))
    hi = cm.merged["sodium_mg"]["hi"]
    assert hi["value"] == 2300          # sodium 2300 mg everywhere; 1500 mg is recorded as advice
    assert {b.prov.rule_id for b in hi["binding"]} >= {"R01", "R04"}
    assert any(r["rule_id"] == "R04b" for r in cm.advice)
    assert "B_sodium_mg_hi" in cm.provenance_registry()


def test_per_kg_rule(kg):
    cm = compile_spec(kg, spec(kg, weight_kg=60, conditions=["ckd"]))
    assert cm.merged["protein_g"]["hi"]["value"] == pytest.approx(36.0)  # KDOQI 3.0.1: 0.55-0.60 g/kg
    assert cm.merged["protein_g"]["lo"]["value"] == pytest.approx(33.0)


def test_exception_suspends_potassium_rule(kg):
    cm = compile_spec(kg, spec(kg, age=62, sex="M", conditions=["hypertension", "ckd"]))
    assert not cm.conflicts
    assert "potassium_mg" not in cm.merged or not cm.merged["potassium_mg"].get("lo")
    assert any(r["rule_id"] == "R05" and r["blocked"] == ["Condition:ckd3"] for r in cm.suspended)


def test_conditional_protein_rules_for_diabetic_ckd(kg):
    cm = compile_spec(kg, spec(kg, weight_kg=70, conditions=["t2dm", "ckd"]))
    m = cm.merged["protein_g"]
    assert m["lo"]["value"] == pytest.approx(42.0) and m["hi"]["value"] == pytest.approx(56.0)
    assert not cm.conflicts
    assert any(g.nutrient == "protein_g" and g.target == pytest.approx(56.0) for g in cm.goals)  # ADA target


def test_flat_table_collapses_the_range(kg):
    """Without only_if / except_if, the non-diabetic CKD ceiling (0.60 g/kg) and the diabetic floor (0.6 g/kg)
    both apply: the 0.6-0.8 g/kg range collapses to a single point and the ADA 0.8 g/kg target is lost."""
    flat = CompileOptions(hierarchy=False, rule_context=False)
    cm = compile_spec(kg, spec(kg, weight_kg=70, conditions=["t2dm", "ckd"]), flat)
    m = cm.merged["protein_g"]
    assert m["lo"]["value"] == pytest.approx(42.0) and m["hi"]["value"] == pytest.approx(42.0)


def test_qualitative_rules_are_advice_not_constraints(kg):
    cm = compile_spec(kg, spec(kg, conditions=["ckd"]))
    assert {r["rule_id"] for r in cm.advice} == {"R12", "R13"}
    assert "phosphorus_mg" not in cm.merged


def test_user_target_conflict_detected(kg):
    cm = compile_spec(kg, spec(kg, weight_kg=70, conditions=["ckd"], nutrient_bounds={"protein_g": {"min": 120}}))
    assert [c.nutrient for c in cm.conflicts] == ["protein_g"]


def test_full_plan_passes_independent_check(kg):
    s = spec(kg, age=55, weight_kg=70, kcal_min=1800, kcal_max=1900,
             conditions=["t2dm", "hypertension"], allergies=["tree nuts"])
    p = plan(kg, compile_spec(kg, s), time_limit=20)
    assert p.status == "optimal"
    ev = Gold().evaluate(s, p.servings, p.intake)
    assert ev.semantic_ok and ev.energy_ok


def test_table_baseline_can_violate(kg):
    s = spec(kg, allergies=["tree nuts"], preferred_foods=["Almonds"], nutrient_bounds={"fat_g": {"min": 70}})
    table = CompileOptions(hierarchy=False, clinical_rules=False, drug_rules=False, diet_rules=False)
    cm = compile_spec(kg, s, table)
    assert "Food:F14" in cm.allowed_foods  # almonds stay available without the hierarchy


def test_substitute_for_excluded_preference(kg):
    cm = compile_spec(kg, spec(kg, allergies=["tree nuts"], preferred_foods=["Almonds"]))
    assert cm.substitutes and kg.name(cm.substitutes[0]["substitute"]) == "Sunflower seeds"


def test_coeliac_excludes_gluten_through_ingredients(kg):
    full = compile_spec(kg, spec(kg, conditions=["coeliac"]))
    flat = compile_spec(kg, spec(kg, conditions=["coeliac"]), CompileOptions(hierarchy=False))
    names = {kg.name(f) for f in full.exclusions}
    assert {"Couscous (cooked)", "Beef barley soup (ready to serve)", "Rye crackers with cheese filling"} <= names
    assert not flat.exclusions


def test_dyslipidaemia_saturated_fat_share(kg):
    cm = compile_spec(kg, spec(kg, conditions=["dyslipidaemia"]))
    (r,) = [r for r in cm.ratios if r.nutrient == "sat_fat_g"]
    assert r.rule == "M6" and r.sense == "max" and r.coef_energy == pytest.approx(0.06) and r.coef_intake == 9


def test_external_gold_combines_sources(kg):
    g = Gold(mode="external")
    s = spec(kg, weight_kg=70, conditions=["t2dm", "ckd", "hypertension"])
    rules = {(r.kind, r.target): r.value for r in g.gold_rules(s) if r.semantic}
    assert rules[("min", "protein_g")] == pytest.approx(42.0) and rules[("max", "protein_g")] == pytest.approx(56.0)
    assert ("min", "potassium_mg") not in rules          # HTN potassium floor removed with CKD
    assert rules[("max", "sodium_mg")] == 2300
    assert rules[("per_1000kcal_min", "fiber_g")] == 14
    s2 = spec(kg, age=60, sex="F", conditions=["osteoporosis"])
    assert {(r.kind, r.target): r.value for r in g.gold_rules(s2)}[("min", "calcium_mg")] == 1200
