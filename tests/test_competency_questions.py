"""Competency questions (CQs): questions the KG must be able to answer.

Each test answers one CQ through the KG query layer (the same queries as
cypher/templates.cypher) and checks the answer on a known case. If a schema
change breaks a CQ, this file fails.
"""
import pytest

from kgdiet import KG, UserSpec, compile_spec


@pytest.fixture(scope="module")
def kg():
    return KG.load()


def names(kg, ids):
    return {kg.name(i) for i in ids}


def test_cq01_allergy_foods_through_subclasses(kg):
    """CQ1: Which foods must someone allergic to X avoid, including subclasses of X?"""
    rows = kg.q_allergen_foods(["Allergen:tree_nut"])
    direct = {kg.name(r["food"]) for r in rows if "ingredient" not in r}
    # the four hand-picked tree nuts, plus the tree nuts added in the 300-food extension
    assert {"Almonds", "Cashews", "Walnuts", "Pine nuts (dried)"} <= direct
    assert any("pecan" in n.lower() for n in direct)   # a subclass added with the extended allergens


def test_cq02_diet_forbidden_foods(kg):
    """CQ2: Which foods does diet pattern P forbid, through the class hierarchy?"""
    rows = kg.q_diet_forbidden_foods(["DietPattern:jain"])
    assert {"Potato (baked with skin)", "Onion (raw)", "Egg (hard-boiled)"} <= names(kg, (r["food"] for r in rows))


def test_cq03_drug_food_avoidance(kg):
    """CQ3: Which foods must someone taking drug D avoid, and how severe is it?"""
    rows = kg.q_drug_avoid_foods(["Drug:phenelzine"])
    direct = {kg.name(r["food"]) for r in rows if "ingredient" not in r}
    assert {"Cheddar cheese", "Parmesan cheese"} <= direct   # plus the aged cheeses added in the 300-food extension
    assert {r["severity"] for r in rows} == {"high"}


def test_cq04_numeric_limits_for_condition(kg):
    """CQ4: Which numeric limits apply to condition C, and on what basis?"""
    rows = [r for r in kg.q_condition_rules(["Condition:ckd3"]) if r["active"] and r["rule_type"] != "ADVISES"]
    assert {(r["nutrient"], r["basis"]) for r in rows} == {("Nutrient:protein_g", "per_kg"), ("Nutrient:sodium_mg", "per_day"),
                                                        ("Nutrient:calcium_mg", "per_day"),
                                                        ("Nutrient:energy_kcal", "per_kg")}   # KDOQI 3.1.1: 25-35 kcal/kg
    rows = [r for r in kg.q_condition_rules(["Condition:osteoporosis"]) if r["active"] and r["rule_type"] != "ADVISES"]
    assert {(r["nutrient"], r["basis"]) for r in rows} == {("Nutrient:calcium_mg", "per_rda")}


def test_cq05_rules_suspended_by_another_condition(kg):
    """CQ5: Which rules of C are suspended because the person also has C2?"""
    rows = kg.q_condition_rules(["Condition:hypertension", "Condition:ckd3"])
    # R05 (potassium floor) and R34 (potassium ceiling, same AHA statement) both carry except_if ckd3
    assert {r["rule_id"] for r in rows if r["blocked"]} == {"R05", "R34"}
    rows = kg.q_condition_rules(["Condition:t2dm", "Condition:ckd3"])
    assert {r["rule_id"] for r in rows if r["blocked"]} == {"R06a", "R06b"}


def test_cq06_rules_that_need_another_condition(kg):
    """CQ6: Which rules apply only when another condition is also present?"""
    rows = kg.q_condition_rules(["Condition:t2dm", "Condition:ckd3"])
    assert {r["rule_id"] for r in rows if r["only_if"] and r["active"]} == {"R03", "R07a", "R07b"}


def test_cq07_guideline_behind_a_rule(kg):
    """CQ7: Which guideline, statement and quote support a rule?"""
    row = next(r for r in kg.q_condition_rules(["Condition:ckd3"]) if r["rule_id"] == "R08")
    assert row["source"].startswith("KDOQI") and row["statement"] == "Guideline 6.5.1 (1B)" and "2.3 g/d" in row["quote"]
    assert row["statement_id"] == "KDOQI-6.5.1"


def test_cq08_qualitative_recommendations(kg):
    """CQ8: Which recommendations for C are qualitative only (not compiled)?"""
    rows = [r for r in kg.q_condition_rules(["Condition:t2dm"]) if r["rule_type"] == "ADVISES"]
    # ADA 2026: saturated fat (R10), sugar-sweetened drinks (R11), carbohydrate education (R37), protein (R38)
    assert {r["rule_id"] for r in rows} == {"R10", "R11", "R37", "R38"}


def test_cq09_drug_advice_and_ranges(kg):
    """CQ9: What must someone taking drug D do about nutrient N (numeric range or advice only)?"""
    assert kg.q_drug_stable(["Drug:warfarin"]) == []          # no numeric range by decision
    (row,) = kg.q_drug_advice(["Drug:warfarin"])
    assert row["nutrient"] == "Nutrient:vitamin_k_ug" and "vitamin K" in row["quote"]
    assert "consistent" in row["statement"]       # the label asks for a consistent intake, not a number


def test_cq09b_two_sided_range_from_one_statement(kg):
    """CQ9b: Which two-sided ranges come from one source statement (diabetes + CKD protein)?"""
    spec = UserSpec.from_dict(dict(id="cq9b", age=60, sex="M", weight_kg=80, kcal_min=2000, kcal_max=2200,
                                   conditions=["t2dm", "ckd"])).resolve(kg)
    cm = compile_spec(kg, spec)
    prot = sorted((b.sense, round(b.value, 2), b.rule, b.prov.group) for b in cm.bounds if b.nutrient == "protein_g")
    assert prot == [("max", 64.0, "M8", "KDOQI-3.0.2"), ("min", 48.0, "M8", "KDOQI-3.0.2")]
    assert [(g.nutrient, round(g.target, 1)) for g in cm.goals if g.prov.rule == "M9" and g.prov.rule_id == "R03"] \
        == [("protein_g", 64.0)]


def test_cq10_targets_by_age_and_sex(kg):
    """CQ10: What are the nutrient targets and upper limits for a given age and sex?"""
    stage = kg.q_life_stage("F", 60)
    dri = {r["nutrient"]: r for r in kg.q_dri(stage)}
    assert dri["Nutrient:calcium_mg"]["rda"] == 1200 and dri["Nutrient:calcium_mg"]["ul"] == 2000


def test_cq11_food_nutrients(kg):
    """CQ11: How much of nutrient N does food F contain per 100 g?"""
    assert kg.food_nutrients("Food:F19")["vitamin_k_ug"] > 400  # spinach is a vitamin K source


def test_cq12_meal_slots(kg):
    """CQ12: Which foods suit meal slot M, and what share of energy should M carry?"""
    slots = kg.q_meal_slots()
    snack = slots["MealSlot:snack"]
    assert "Food:F14" in snack["foods"] and snack["share_max"] == 0.15


def test_cq13_substitutes(kg):
    """CQ13: Which allowed food can replace an excluded food F?"""
    assert kg.q_substitutes("Food:F14")[0]["food"] == "Food:F17"


def test_cq14_contradicting_rules(kg):
    """CQ14: Which rules contradict each other for a given person (derived by the compiler)?"""
    spec = UserSpec.from_dict(dict(id="cq14", age=50, sex="M", weight_kg=70, kcal_min=2000, kcal_max=2200,
                                   conditions=["ckd"], nutrient_bounds={"protein_g": {"min": 120}})).resolve(kg)
    (conflict,) = compile_spec(kg, spec).conflicts
    assert conflict.nutrient == "protein_g" and conflict.hi_provs[0].rule_id == "R06a"


def test_cq15_path_explaining_an_exclusion(kg):
    """CQ15: Which KG path explains why food F was excluded for a person?"""
    spec = UserSpec.from_dict(dict(id="cq15", age=40, sex="F", weight_kg=60, kcal_min=1800, kcal_max=2000,
                                   allergies=["tree nuts"])).resolve(kg)
    path = compile_spec(kg, spec).exclusions["Food:F14"][0].path
    assert path[:3] == ["User", "HAS_ALLERGY", "Allergen:tree_nut"] and "Allergen:almond" in path


def test_cq16_composite_foods_through_ingredients(kg):
    """CQ16: Which composite foods must someone allergic to X avoid because an ingredient carries X?"""
    rows = kg.q_allergen_foods(["Allergen:tree_nut"])
    via = {kg.name(r["food"]): kg.name(r["ingredient"]) for r in rows if "ingredient" in r}
    assert via["Trail mix (regular, unsalted)"] == "Almonds"
    assert via["Pesto sauce (refrigerated)"] == "Pine nuts (dried)"
    assert all("HAS_INGREDIENT(inv)" in r["path"] for r in rows if "ingredient" in r)
    # without the closure (ablation), composites slip through
    flat = kg.q_allergen_foods(["Allergen:tree_nut"], hierarchy=False)
    assert not any(kg.nodes[r["food"]]["key"].startswith("C") for r in flat)


def test_cq17_condition_exclusion_through_hierarchy_and_ingredients(kg):
    """CQ17: Which foods must someone with coeliac disease avoid (class hierarchy + ingredient closure)?"""
    rows = kg.q_condition_forbidden_foods(["Condition:coeliac"])
    got = {kg.name(r["food"]) for r in rows}
    assert {"Whole wheat bread", "Couscous (cooked)", "Barley (pearled, cooked)", "Rye bread",
            "Mushroom barley soup (prepared)", "Cheese pizza (regular crust)"} <= got
    assert "Rolled oats (dry)" not in got                     # oats: advice only
    assert kg.q_condition_forbidden_foods(["Condition:coeliac"], hierarchy=False) == []


def test_cq18_bound_relative_to_reference_value(kg):
    """CQ18: Which bound depends on the person's DRI group (osteoporosis calcium = the group's RDA)?"""
    for sex, age, want in (("F", 60, 1200), ("M", 60, 1000), ("M", 75, 1200), ("F", 40, 1000)):
        spec = UserSpec.from_dict(dict(id="cq18", age=age, sex=sex, weight_kg=65, kcal_min=1800, kcal_max=2000,
                                       conditions=["osteoporosis"])).resolve(kg)
        (b,) = [b for b in compile_spec(kg, spec).bounds if b.prov.rule_id == "R14"]
        assert (b.nutrient, b.sense, b.value) == ("calcium_mg", "min", want)
