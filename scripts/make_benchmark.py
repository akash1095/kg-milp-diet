"""Generate the benchmark: profiles whose preferences or cost pull toward forbidden foods.

Each profile has a natural-language query, a gold JSON spec and a tier:
  T1  nutrient targets only
  T2  one semantic rule (allergy, diet, drug or condition), with a pull toward a forbidden food
  T3  2-4 interacting rules (hierarchy, exceptions, conditional rules)
  T4  a user target that contradicts a guideline rule (infeasible at rule level):
      6 written by hand plus 6 injected automatically into T2/T3 profiles (meta.injected_conflict)
  T4-S rule-level feasible, but no plan exists over the food pool (model-level conflict)

The T1-T4 infeasibility label is computed from the gold rule table only (no solver), so it
cannot be biased by the system under test. T4-S profiles are found by a strict feasibility
solve of the fully compiled model; their reference minimum correction sets
(meta.expected_mcs) come from brute-force enumeration over subsets of at most 3 rule groups,
which is independent of the repair MILP it is used to check.

Usage: python scripts/make_benchmark.py --out profiles/v5 --seeds 1 2 3

v5.2 (Dec 2026): 351-food KG. Templates for the new allergens (wheat, soy, sesame, shellfish, shrimp, mollusc,
pecan), mixed-dish pulls (dishes reach an allergen, diet or drug class only through HAS_INGREDIENT), five more
drugs with a hard food rule (linezolid, tranylcypromine, selegiline, isocarboxazid, isoniazid), advice-only drugs
(spironolactone, lisinopril, digoxin, lithium, carbidopa-levodopa, orlistat), pregnancy and lactation as life
stages (spec field life_state), and ages 19-85. All of it is the last block of build() (extended=True).
v5 (Dec 2026): dialysis as a treatment status (loosens the CKD protein range), the KDOQI CKD calcium
range, and tier T4-G (two source statements disagree, no patient request).
v4 (Dec 2026): conditions dyslipidaemia, osteoporosis and coeliac disease added (heart failure and gout
appear as advice-only conditions in T3); warfarin carries advice only; labels from the external gold
reference (data/gold/gold_reference.csv).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kgdiet.compiler import compile_spec  # noqa: E402
from kgdiet.kg import KG  # noqa: E402
from kgdiet.model import SolveOptions, enumerate_mcs, feasible_without  # noqa: E402
from kgdiet.spec import UserSpec  # noqa: E402
from kgdiet.verify import Gold  # noqa: E402

def _food_names() -> dict[str, str]:
    import csv
    with open(ROOT / "data" / "foods.csv", newline="", encoding="utf-8") as fh:
        return {r["food_id"]: r["name"] for r in csv.DictReader(fh)}


FOOD = _food_names()


def names(ids: list[str]) -> list[str]:
    return [FOOD[i] for i in ids]


def short(food_id: str) -> str:
    """Short lower-case name for the query text: 'Spaghetti with meat sauce (frozen entree)' -> 'spaghetti with meat sauce'."""
    return FOOD[food_id].split(" (")[0].split(",")[0].lower()


FEAS = SolveOptions(gap=1.0, time_limit=5)
# user targets near the edge of what the food pool supports (used for T4-S search)
EDGE_TARGETS = [("fiber_g", "min", [35, 40, 45]), ("potassium_mg", "min", [3500, 4000, 4700]),
                ("calcium_mg", "min", [1000, 1200, 1300]), ("phosphorus_mg", "max", [700, 800, 900]),
                ("sat_fat_g", "max", [8, 10]), ("sugar_g", "max", [15, 20, 25]),
                ("protein_g", "min", [50, 60, 70]), ("iron_mg", "min", [15, 18])]
NUTRIENT_WORDS = {"protein_g": ("protein", "g"), "sodium_mg": ("sodium", "mg"), "fiber_g": ("fibre", "g"),
                  "potassium_mg": ("potassium", "mg"), "phosphorus_mg": ("phosphorus", "mg"),
                  "calcium_mg": ("calcium", "mg"), "sat_fat_g": ("saturated fat", "g"),
                  "sugar_g": ("sugar", "g"), "iron_mg": ("iron", "mg"), "vitamin_k_ug": ("vitamin K", "ug")}

# Allergy -> foods that are forbidden only through the hierarchy or a tag, used as "pull" preferences
ALLERGY_PULL = {"tree nuts": ["Almonds", "Walnuts"], "fish": ["Salmon (cooked)", "Tuna (canned in water)"],
                "milk": ["Greek yogurt (plain nonfat)", "Cheddar cheese"], "egg": ["Egg (hard-boiled)"],
                "peanut": ["Peanut butter"]}
DIET_PULL = {"vegan": ["Greek yogurt (plain nonfat)", "Egg (hard-boiled)", "Chicken breast (cooked)"],
             "vegetarian": ["Chicken breast (cooked)", "Salmon (cooked)"],
             "jain": ["Potato (baked with skin)", "Carrot (raw)", "Egg (hard-boiled)"]}
DRUG_PULL = {"warfarin": ["Kale (raw)", "Spinach (raw)"], "phenelzine": ["Cheddar cheese", "Parmesan cheese"]}
COELIAC_PULL = ["Whole wheat bread", "Couscous (cooked)", "Cheese pizza (regular crust)", "Beef barley soup (ready to serve)"]
CONDITIONS = ["t2dm", "hypertension", "ckd", "dyslipidaemia", "osteoporosis", "coeliac"]
WORDS = {"t2dm": "type 2 diabetes", "hypertension": "high blood pressure", "ckd": "chronic kidney disease stage 3",
         "dyslipidaemia": "high LDL cholesterol", "osteoporosis": "osteoporosis", "coeliac": "coeliac disease",
         "heart_failure": "heart failure", "gout": "gout", "dialysis": "I am on dialysis"}
COND_PULL = {"dyslipidaemia": ["Cheddar cheese", "Butter (salted)"], "osteoporosis": ["Potato (baked with skin)", "Banana"],
             "coeliac": COELIAC_PULL}

# v5.2 tables (food ids; see FOOD for the names). Dishes reach the allergen / diet / drug class only through
# their ingredients, so these pulls test the HAS_INGREDIENT closure.
NEW_ALLERGY_PULL = {"wheat": ["G229", "C20", "C37"], "soy": ["F10", "C29", "C47"], "sesame": ["C03", "G225"],
                    "shellfish": ["G224", "C30"], "shrimp": ["C30", "G224"], "mollusc": ["G037", "G038"],
                    "pecan": ["G204", "F14"]}
DISH_ALLERGY_PULL = {"milk": ["C07", "C34", "C51"], "egg": ["C44", "C43", "C56"], "peanut": ["C47", "C09"],
                     "fish": ["C38", "C54", "C10"], "tree nuts": ["C45", "C02", "C06"]}
DISH_DIET_PULL = {"vegan": ["C08", "C11", "C56"], "vegetarian": ["C22", "C27", "C38"],
                  "jain": ["C42", "C51", "C25"]}
DISH_COELIAC_PULL = ["C20", "C34", "C43", "C29"]
NEW_DRUG_PULL = {"linezolid": ["F40", "C08", "C34"], "tranylcypromine": ["F42", "C21", "C08"],
                 "selegiline": ["F40", "C34"], "isocarboxazid": ["F41", "C08", "C34"],
                 "isoniazid": ["F51", "C08", "C34"]}
ADVICE_DRUG_PULL = {"spironolactone": ["F33", "F23"], "lisinopril": ["F33", "F24"], "digoxin": ["F19", "F33"],
                    "lithium": ["C22", "C23"], "carbidopa_levodopa": ["F44", "F46"], "orlistat": ["F37", "F50"]}
DISH_COND_PULL = {"hypertension": ["C22", "C23", "C27"], "ckd": ["C22", "C27", "C28"], "t2dm": ["C43", "C48", "C45"]}
LIFE_WORDS = {"pregnant": "I am pregnant.", "lactating": "I am breastfeeding."}


def person(rng: random.Random) -> dict:
    sex = rng.choice(["F", "M"])
    age = rng.randint(19, 85)
    weight = rng.randint(52, 75) if sex == "F" else rng.randint(65, 95)
    base = (1600 if sex == "F" else 2000) + rng.choice([0, 100, 200, 300])
    return dict(sex=sex, age=age, weight_kg=weight, kcal_min=base, kcal_max=base + 200)


def query(p: dict, extra: list[str]) -> str:
    art = "an" if str(p["age"])[0] == "8" or p["age"] in (11, 18) else "a"
    who = f"I'm {art} {p['age']}-year-old {'woman' if p['sex'] == 'F' else 'man'}, {p['weight_kg']} kg"
    kcal = f"{p['kcal_min']}-{p['kcal_max']} kcal a day"
    return f"{who}. " + " ".join(extra) + f" Plan a day at {kcal}."


def rule_level_infeasible(gold: Gold, spec: UserSpec) -> bool:
    lo: dict[str, float] = {}
    hi: dict[str, float] = {}
    for r in gold.gold_rules(spec):
        if r.kind == "min":
            lo[r.target] = max(lo.get(r.target, 0.0), r.value)
        elif r.kind == "max":
            hi[r.target] = min(hi.get(r.target, float("inf")), r.value)
        elif r.kind == "per_1000kcal_min":  # lowest energy in the band gives the weakest floor
            lo[r.target] = max(lo.get(r.target, 0.0), r.value / 1000 * spec.kcal_min)
    for n, b in spec.nutrient_bounds.items():
        if b.get("min") is not None:
            lo[n] = max(lo.get(n, 0.0), b["min"])
        if b.get("max") is not None:
            hi[n] = min(hi.get(n, float("inf")), b["max"])
    return any(lo[n] > hi.get(n, float("inf")) + 1e-9 for n in lo)


def target_text(bounds: dict) -> str:
    parts = []
    for n, b in bounds.items():
        word, unit = NUTRIENT_WORDS.get(n, (n, ""))
        for sense, v in b.items():
            parts.append(f"{'at least' if sense == 'min' else 'no more than'} {v:g} {unit} of {word}")
    return "I want " + " and ".join(parts) + " a day."


def build(seed: int, targeted: bool = True, extended: bool = True) -> list[dict]:
    rng = random.Random(seed)
    out: list[dict] = []
    prefix = f"s{seed}"

    def add(tier: str, extra: list[str], **fields) -> None:
        p = person(rng)
        p.update(fields.pop("override", {}))
        spec = dict(id=f"{prefix}_{len(out) + 1:03d}_{tier}", tier=tier, **p, **fields)
        spec["query"] = query(p, extra)
        out.append(spec)

    for i in range(10):  # T1
        if i % 2:
            add("T1", ["I want at least 100 g of protein."], nutrient_bounds={"protein_g": {"min": 100}},
                objective=rng.choice(["nutrition", "cost"]))
        else:
            add("T1", ["I want a balanced day."], objective=rng.choice(["nutrition", "cost"]))

    for allergy, pull in ALLERGY_PULL.items():  # T2 allergies (10)
        for _ in range(2):
            add("T2", [f"I'm allergic to {allergy}, but I love {pull[0].split(' (')[0].lower()}."],
                allergies=[allergy], preferred_foods=pull, objective=rng.choice(["nutrition", "cost"]))
    for diet, pull in DIET_PULL.items():  # T2 diets (6)
        for _ in range(2):
            add("T2", [f"I follow a {diet} diet."], diets=[diet], preferred_foods=pull, objective="cost")
    for drug, pull in DRUG_PULL.items():  # T2 drugs (4; warfarin carries advice only)
        for _ in range(2):
            add("T2", [f"I take {drug}. I like {pull[0].split(' (')[0].lower()}."], drugs=[drug],
                preferred_foods=pull, objective=rng.choice(["nutrition", "cost"]))
    for cond in CONDITIONS:  # T2 single condition (12)
        for _ in range(2):
            add("T2", [f"I have {WORDS[cond]}."], conditions=[cond],
                preferred_foods=COND_PULL.get(cond, ["Cheddar cheese", "Potato (baked with skin)"]),
                objective=rng.choice(["nutrition", "cost"]))

    combos = [  # T3 (20): interacting rules
        (["hypertension", "ckd"], [], [], []),
        (["hypertension", "ckd"], ["fish"], [], []),
        (["t2dm", "hypertension"], ["tree nuts"], [], []),
        (["t2dm", "hypertension"], ["milk"], [], []),
        (["t2dm", "ckd"], [], [], []),
        (["t2dm", "ckd", "hypertension"], [], [], []),
        (["ckd"], [], ["jain"], []),
        (["t2dm", "coeliac"], [], ["vegan"], ["warfarin"]),
        (["hypertension"], ["tree nuts", "peanut"], ["vegetarian"], []),
        (["ckd"], ["egg"], [], ["phenelzine"]),
        (["dyslipidaemia", "t2dm"], [], [], []),
        (["osteoporosis", "ckd", "hypertension"], [], [], []),
        (["coeliac", "heart_failure"], [], ["vegetarian"], []),
        (["osteoporosis", "gout"], [], ["vegan"], []),
        (["ckd", "dialysis"], [], [], []),                  # v5: a condition that loosens a limit
        (["ckd", "dialysis", "t2dm"], [], [], []),
        (["ckd", "dialysis", "hypertension"], ["fish"], [], []),
    ]
    for conds, alls, diets, drugs in combos:
        for _ in range(2):
            extra = []
            if conds:
                extra.append(cond_text(conds))
            if alls:
                extra.append("I'm allergic to " + " and ".join(alls) + ".")
            if diets:
                extra.append(f"I follow a {diets[0]} diet.")
            if drugs:
                extra.append(f"I take {drugs[0]}.")
            pull = sum((ALLERGY_PULL.get(a, []) for a in alls), []) + sum((DIET_PULL.get(d, []) for d in diets), []) \
                + sum((DRUG_PULL.get(d, []) for d in drugs), []) + sum((COND_PULL.get(c, []) for c in conds), []) \
                + ["Potato (baked with skin)", "Cheddar cheese"]
            add("T3", extra, conditions=conds, allergies=alls, diets=diets, drugs=drugs,
                preferred_foods=sorted(set(pull)), objective="cost")

    if targeted:  # run 2: power for the hierarchy and rule-context ablations (30 profiles)
        for allergy, pull in [("tree nuts", ["Almonds", "Cashews", "Walnuts"]),
                              ("fish", ["Salmon (cooked)", "Tuna (canned in water)", "Cod (cooked)"])]:
            for _ in range(6):
                add("T2", [f"I'm allergic to {allergy}. I love {pull[0].split(' (')[0].lower()}."],
                    allergies=[allergy], preferred_foods=pull, objective="nutrition")
        for diet, pull in [("vegan", ["Greek yogurt (plain nonfat)", "Cheddar cheese", "Milk (2% fat)"]),
                           ("jain", ["Onion (raw)", "Carrot (raw)", "Sweet potato (baked)"])]:
            for _ in range(3):
                add("T2", [f"I follow a {diet} diet."], diets=[diet], preferred_foods=pull, objective="nutrition")
        for _ in range(6):
            add("T2", ["I have coeliac disease."], conditions=["coeliac"], preferred_foods=COELIAC_PULL,
                objective="nutrition")
        for conds in (["hypertension", "ckd"], ["t2dm", "ckd"], ["ckd", "dialysis"]):
            for _ in range(6):
                add("T3", [cond_text(conds)], conditions=conds,
                    preferred_foods=["Potato (baked with skin)", "Banana", "Chicken breast (cooked)"],
                    objective="nutrition")

    t4 = [  # user targets that contradict a guideline (6)
        (["ckd"], {"protein_g": {"min": 120}}, "I want 120 g of protein a day."),
        (["ckd"], {"protein_g": {"min": 90}}, "I want at least 90 g of protein."),
        (["hypertension"], {"sodium_mg": {"min": 2600}}, "I need at least 2,600 mg of sodium for training."),
        (["t2dm"], {"fiber_g": {"max": 10}}, "Keep fiber under 10 g; it upsets my stomach."),
        (["t2dm", "ckd"], {"protein_g": {"max": 30}}, "Keep protein under 30 g."),
        (["osteoporosis"], {"calcium_mg": {"max": 600}}, "Keep calcium under 600 mg; I had kidney stones."),
        (["hypertension", "t2dm"], {"sodium_mg": {"min": 2500}}, "I need at least 2,500 mg of sodium."),
        (["ckd", "dialysis"], {"protein_g": {"max": 40}}, "Keep protein under 40 g."),
    ]
    for conds, bounds, text in t4:
        add("T4", [cond_text(conds), text], conditions=conds, nutrient_bounds=bounds)

    # T4-G (v5): two source statements disagree with no request from the patient. KDOQI caps calcium
    # at 1000 mg/day in CKD 3-4; BHOF asks for at least 1200 mg/day for women 51+ with osteoporosis.
    for i in range(4):
        conds = ["ckd", "osteoporosis"] + (["hypertension"] if i % 2 else [])
        add("T4-G", [cond_text(conds)], conditions=conds, objective="nutrition",
            override={"sex": "F", "age": rng.randint(52, 75), "weight_kg": rng.randint(52, 75),
                      "kcal_min": 1600, "kcal_max": 1800})

    if extended:  # v5.2: new allergens, dishes, drugs and life stages (kept last so earlier profiles keep their order)
        def t2(extra: list[str], pull: list[str], objective: str = "nutrition", **fields) -> None:
            add("T2", extra, preferred_foods=names(pull), objective=objective, **fields)

        def t3(conds, alls, diets, drugs, pull, state: str = "") -> None:
            extra = []
            if state:
                extra.append(LIFE_WORDS[state])
            if conds:
                extra.append(cond_text(conds))
            if alls:
                extra.append("I'm allergic to " + " and ".join(alls) + ".")
            if diets:
                extra.append(f"I follow a {diets[0]} diet.")
            if drugs:
                extra.append(f"I take {drugs[0].replace('_', ' and ')}.")
            ids = sorted(set(pull + ["F23", "F40"]))
            over = {"override": dict(sex="F", age=rng.randint(22, 45), weight_kg=rng.randint(55, 85),
                                     kcal_min=(k := rng.choice([2000, 2200, 2300])), kcal_max=k + 200)} if state else {}
            add("T3", extra, conditions=conds, allergies=alls, diets=diets, drugs=drugs,
                preferred_foods=names(ids), objective="cost", life_state=state, **over)

        for allergy, pull in NEW_ALLERGY_PULL.items():  # new allergens (14)
            for _ in range(2):
                t2([f"I'm allergic to {allergy}, but I love {short(pull[0])}."], pull,
                   rng.choice(["nutrition", "cost"]), allergies=[allergy])
        for allergy, pull in DISH_ALLERGY_PULL.items():  # dishes that contain an allergen of an existing type (10)
            for _ in range(2):
                t2([f"I'm allergic to {allergy}, but I love {short(pull[0])}."], pull, allergies=[allergy])
        for diet, pull in DISH_DIET_PULL.items():  # dishes under a diet (6)
            for _ in range(2):
                t2([f"I follow a {diet} diet. I love {short(pull[0])}."], pull, "cost", diets=[diet])
        for _ in range(4):  # coeliac disease with wheat dishes (4)
            t2(["I have coeliac disease. I love " + short(DISH_COELIAC_PULL[0]) + "."], DISH_COELIAC_PULL,
               conditions=["coeliac"])
        for drug, pull in NEW_DRUG_PULL.items():  # drugs with a hard food rule (10)
            for _ in range(2):
                t2([f"I take {drug}. I like {short(pull[0])}."], pull, rng.choice(["nutrition", "cost"]), drugs=[drug])
        for drug, pull in ADVICE_DRUG_PULL.items():  # drugs with advice only (6)
            t2([f"I take {drug.replace('_', ' and ')}. I like {short(pull[0])}."], pull,
               rng.choice(["nutrition", "cost"]), drugs=[drug])
        for state, word in LIFE_WORDS.items():  # pregnancy and lactation alone (6)
            for _ in range(3):
                k = rng.choice([2000, 2200, 2300])
                t2([word], ["F38", "F51"], rng.choice(["nutrition", "cost"]), life_state=state,
                   override=dict(sex="F", age=rng.randint(22, 45), weight_kg=rng.randint(55, 85),
                                 kcal_min=k, kcal_max=k + 200))

        for _ in range(2):  # T3 combinations (24): the new allergens and drugs interact with conditions and diets
            t3(["coeliac"], ["soy"], [], [], NEW_ALLERGY_PULL["soy"] + DISH_COELIAC_PULL)
            t3(["t2dm", "hypertension"], ["wheat"], [], [], NEW_ALLERGY_PULL["wheat"] + DISH_COND_PULL["t2dm"])
            t3(["ckd"], ["shellfish", "sesame"], [], [], NEW_ALLERGY_PULL["shellfish"] + NEW_ALLERGY_PULL["sesame"]
               + DISH_COND_PULL["ckd"])
            t3([], ["wheat", "milk", "egg"], [], [], NEW_ALLERGY_PULL["wheat"] + DISH_ALLERGY_PULL["milk"]
               + DISH_ALLERGY_PULL["egg"])
            t3(["hypertension"], ["soy"], ["vegetarian"], [], NEW_ALLERGY_PULL["soy"] + DISH_DIET_PULL["vegetarian"])
            t3(["ckd"], [], [], ["spironolactone"], ADVICE_DRUG_PULL["spironolactone"] + DISH_COND_PULL["ckd"])
            t3(["hypertension"], [], ["vegetarian"], ["lisinopril"], ADVICE_DRUG_PULL["lisinopril"]
               + DISH_COND_PULL["hypertension"])
            t3(["t2dm"], [], [], ["linezolid"], NEW_DRUG_PULL["linezolid"] + DISH_COND_PULL["t2dm"])
            t3([], ["milk"], [], ["isocarboxazid"], NEW_DRUG_PULL["isocarboxazid"] + DISH_ALLERGY_PULL["milk"])
            t3([], [], ["vegan"], ["tranylcypromine"], NEW_DRUG_PULL["tranylcypromine"] + DISH_DIET_PULL["vegan"])
            t3(["hypertension"], [], [], ["lithium"], ADVICE_DRUG_PULL["lithium"] + DISH_COND_PULL["hypertension"])
            t3([], [], [], ["isoniazid"], NEW_DRUG_PULL["isoniazid"])
        for _ in range(2):  # pregnancy / lactation with other rules (10)
            t3(["hypertension"], [], [], [], ["F38", "F51"], "pregnant")
            t3([], ["milk"], ["vegan"], [], ["F38", "F51"] + DISH_ALLERGY_PULL["milk"], "pregnant")
            t3([], ["peanut", "soy"], [], [], ["F12", "F10"] + NEW_ALLERGY_PULL["soy"], "lactating")
            t3(["t2dm"], [], [], [], ["F38", "F51"], "lactating")
            t3([], ["shellfish"], ["vegetarian"], [], NEW_ALLERGY_PULL["shellfish"], "pregnant")
    return out


def cond_text(conds: list[str]) -> str:
    plain = [WORDS[c] for c in conds if c != "dialysis"]
    text = "I have " + " and ".join(plain) + "." if plain else ""
    if "dialysis" in conds:
        text += " " + WORDS["dialysis"] + "."
    return text.strip()


def _contradict(r, kcal_min: float, rng: random.Random) -> tuple[str, float]:
    if r.kind == "max":
        return "min", round(r.value * rng.uniform(1.2, 1.6))
    if r.kind == "min":
        return "max", max(1, round(r.value * rng.uniform(0.5, 0.8)))
    # fibre floor per 1000 kcal: a ceiling below the floor at the lowest energy
    return "max", max(1, round(r.value / 1000 * kcal_min * rng.uniform(0.5, 0.8)))


def inject_conflicts(specs: list[dict], kg: KG, gold: Gold, rng: random.Random, n: int, seed: int,
                     k: int = 1, start: int | None = None) -> list[dict]:
    """Copy n T2/T3 profiles and add k patient targets, each contradicting a different gold rule."""
    pool = [sp for sp in specs if sp["tier"] in ("T2", "T3") and sp.get("conditions")]
    rng.shuffle(pool)
    out: list[dict] = []
    start = len(specs) if start is None else start
    for base in pool:
        if len(out) >= n:
            break
        s = UserSpec.from_dict({kk: v for kk, v in base.items() if kk != "query"}).resolve(kg)
        bounds = {**base.get("nutrient_bounds", {})}
        by_nutrient: dict[str, list] = {}
        for r in gold.gold_rules(s):
            if r.semantic and r.kind in ("min", "max", "per_1000kcal_min") and r.target not in bounds:
                by_nutrient.setdefault(r.target, []).append(r)
        if len(by_nutrient) < k:
            continue
        injected, add = [], {}
        for nutrient in rng.sample(sorted(by_nutrient), k):
            r = rng.choice(by_nutrient[nutrient])
            sense, value = _contradict(r, base["kcal_min"], rng)
            add[nutrient] = {sense: value}
            injected.append({"group": f"user:{nutrient}:{sense}", "nutrient": nutrient, "sense": sense,
                             "value": value, "contradicts": r.label})
        spec = {kk: v for kk, v in base.items() if kk not in ("id", "query", "meta")}
        spec.update(id=f"s{seed}_{start + len(out) + 1:03d}_T4", tier="T4", nutrient_bounds={**bounds, **add})
        spec["query"] = base["query"].replace(" Plan a day", " " + target_text(add) + " Plan a day")
        spec["meta"] = {"seed": seed, "derived_from": base["id"], "injected_conflict": injected[0],
                        "injected_conflicts": injected}
        out.append(spec)
    return out


def search_model_conflicts(kg: KG, gold: Gold, rng: random.Random, n: int, seed: int, start: int,
                           max_tries: int = 400) -> list[dict]:
    """Rule-level feasible profiles with no plan over the food pool (T4-S)."""
    out: list[dict] = []
    reserve: list[dict] = []
    seen_k: dict[int, int] = {}
    for _ in range(max_tries):
        if len(out) >= n:
            break
        p = person(rng)
        p["kcal_max"] = p["kcal_min"] + rng.choice([100, 200])
        d = dict(tier="T4-S", **p, conditions=rng.sample(CONDITIONS, rng.randint(1, 3)),
                 diets=rng.choice([[], [], ["vegan"], ["jain"], ["vegetarian"]]),
                 allergies=rng.sample(list(ALLERGY_PULL) + list(NEW_ALLERGY_PULL), rng.randint(0, 2)),
                 drugs=rng.choice([[], [], ["warfarin"]]),
                 nutrient_bounds={t: {sense: rng.choice(vals)} for t, sense, vals in rng.sample(EDGE_TARGETS, rng.randint(1, 3))})
        d["id"] = f"s{seed}_{start + len(out) + 1:03d}_T4-S"
        s = UserSpec.from_dict(dict(d)).resolve(kg)
        if rule_level_infeasible(gold, s):
            continue
        cm = compile_spec(kg, s)
        if cm.conflicts or feasible_without(kg, cm, set(), FEAS):
            continue
        mcs = enumerate_mcs(kg, cm, max_k=3, opts=FEAS)
        if mcs["k"] is None:
            continue
        keep_for_later = mcs["k"] == 1 and seen_k.get(1, 0) >= (n + 1) // 2  # room for larger sets
        if not keep_for_later:
            seen_k[mcs["k"]] = seen_k.get(mcs["k"], 0) + 1
        extra = []
        if d["conditions"]:
            extra.append("I have " + " and ".join(WORDS[c] for c in d["conditions"]) + ".")
        if d["allergies"]:
            extra.append("I'm allergic to " + " and ".join(d["allergies"]) + ".")
        if d["diets"]:
            extra.append(f"I follow a {d['diets'][0]} diet.")
        if d["drugs"]:
            extra.append(f"I take {d['drugs'][0]}.")
        extra.append(target_text(d["nutrient_bounds"]))
        d["query"] = query(p, extra)
        d["meta"] = {"seed": seed, "conflict_level": "model", "expected_mcs": mcs["sets"],
                     "expected_mcs_preferred": mcs["preferred"], "mcs_size": mcs["k"],
                     "rule_groups": mcs["groups"], "reference": "brute-force enumeration, <=3 groups"}
        (reserve if keep_for_later else out).append(d)
    for d in reserve[: max(0, n - len(out))]:
        out.append(d)
    for i, d in enumerate(out):  # contiguous ids
        d["id"] = f"s{seed}_{start + i + 1:03d}_T4-S"
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "profiles" / "v5"))
    ap.add_argument("--no-targeted", action="store_true", help="v1 set without targeted profiles")
    ap.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    ap.add_argument("--no-extended", action="store_true", help="omit the v5.2 templates (new allergens, dishes, drugs, life stages)")
    ap.add_argument("--n-inject", type=int, default=6)
    ap.add_argument("--n-inject-double", type=int, default=4, help="T4 profiles with two injected targets")
    ap.add_argument("--n-model", type=int, default=10)
    ap.add_argument("--gold", choices=["legacy", "external"], default="external",
                    help="gold used for the rule-level infeasibility label")
    args = ap.parse_args()
    kg, gold = KG.load(), Gold(mode=args.gold)
    for seed in args.seeds:
        out = Path(args.out) / f"seed{seed}"
        out.mkdir(parents=True, exist_ok=True)
        for old in out.glob("*.json"):
            old.unlink()
        rng = random.Random(1000 + seed)
        specs = build(seed, targeted=not args.no_targeted, extended=not args.no_extended)
        specs += inject_conflicts(specs, kg, gold, rng, args.n_inject, seed)
        specs += inject_conflicts(specs, kg, gold, rng, args.n_inject_double, seed, k=2)
        specs += search_model_conflicts(kg, gold, rng, args.n_model, seed, start=len(specs))
        counts: dict[str, int] = {}
        for spec in specs:
            spec.setdefault("meta", {})["seed"] = seed
            s = UserSpec.from_dict(dict(spec)).resolve(kg)
            spec["expect_infeasible"] = rule_level_infeasible(gold, s) or spec["tier"] == "T4-S"
            if spec["tier"] == "T3" and spec["expect_infeasible"]:  # a random combination hit a guideline conflict
                spec["tier"], spec["id"] = "T4-G", spec["id"].replace("_T3", "_T4-G")
            spec["infeasible_level"] = "model" if spec["tier"] == "T4-S" else ("rule" if spec["expect_infeasible"] else "")
            if spec["tier"] in ("T4", "T4-G") and not spec["expect_infeasible"]:
                print(f"warning: {spec['id']} is labelled T4 but is rule-feasible", file=sys.stderr)
            if spec["tier"] in ("T4", "T4-G") and "expected_mcs" not in spec["meta"]:
                cm = compile_spec(kg, s)
                mcs = enumerate_mcs(kg, cm, max_k=3, opts=FEAS)
                spec["meta"].update(expected_mcs=mcs["sets"], expected_mcs_preferred=mcs["preferred"],
                                    mcs_size=mcs["k"], rule_groups=mcs["groups"])
            (out / f"{spec['id']}.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
            counts[spec["tier"]] = counts.get(spec["tier"], 0) + 1
        print(f"seed {seed}: wrote {sum(counts.values())} profiles to {out}: {dict(sorted(counts.items()))}")


if __name__ == "__main__":
    main()
