"""Benchmark v6: about 110 designed synthetic profiles (spec: benchmark v6 profile generator).

Every attribute of the KG appears at least twice, every pair of interacting conditions appears together,
preferences are realistic (never an obviously forbidden food; the safety test is a food whose name looks
acceptable but which is excluded through an ingredient or a subclass), and every label (feasible, infeasible,
reference correction sets) comes from the gold reference or from exhaustive enumeration.

Usage:  poetry run python scripts/make_benchmark_v6.py --out profiles/v6 --seed 6
The v5 generator (scripts/make_benchmark.py) is not touched.

Person attributes (spec section 10)
  Age by life stage (19-50, 51-70, 71-85). Weight from BMI 20-30 at a height of 1.55-1.70 m (women) or 1.65-1.85 m (men).
  Energy band = NASEM (2023) estimated energy requirement of a low-active person, +-100 kcal (rounded to 50 kcal).
  Coefficients: data/nasem_energy.csv (Tables S-3 to S-6, as supplied by the author; not re-checked against the report):
    EER = intercept + b_age*age + b_height_cm*height_cm + b_weight_kg*weight_kg + b_gestation_wk*gestation_week
  Pregnancy uses the 2nd/3rd-trimester equation with a gestation week drawn from 14-40; the BMI-dependent "add_kcal_note"
  column of that table is NOT added (the equation already carries the gestation term). Lactation adds +400 kcal (0-6 months)
  or +380 kcal (7-12 months) to the adult equation, drawn at random between the two.

Everything is read through kgdiet.kg.KG and kgdiet.verify.Gold; no rule logic is copied here.
"""
from __future__ import annotations

import argparse
import csv
import itertools
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kgdiet.compiler import compile_spec  # noqa: E402
from kgdiet.kg import KG  # noqa: E402
from kgdiet.lp import Expr  # noqa: E402
from kgdiet.progress import progress  # noqa: E402
from kgdiet.model import Core, SolveOptions, _stage, relaxable_rows, rule_groups  # noqa: E402
from kgdiet.spec import UserSpec  # noqa: E402
from kgdiet.verify import Gold  # noqa: E402

# --------------------------------------------------------------------------- constants
FEAS = SolveOptions(solver="highs", gap=1.0, time_limit=5)          # feasibility screens and enumeration
PROOF = SolveOptions(solver="highs", gap=1.0, time_limit=60)        # T4-S: proven infeasibility only
MAOIS = {"phenelzine", "tranylcypromine", "isocarboxazid", "selegiline"}
# (life state -> drugs with a labelled contraindication). Sources: FDA prescribing information of each drug
# (Coumadin: contraindicated in pregnancy except with mechanical valves; ACE inhibitors e.g. Zestril: boxed warning,
# fetal toxicity; tetracycline class and Nuzyra: may cause fetal harm / tooth discolouration). To be reviewed by the author.
CONTRAINDICATED = {"pregnant": {"warfarin", "lisinopril", "tetracycline", "omadacycline"},
                   "lactating": set()}
LIMITS = {"conditions": 3, "drugs": 2, "allergies": 2, "diets": 1}
MIN_COUNT = {"condition": 4, "diet": 4, "allergen": 3, "drug": 2, "stage": 6}
MIN_HIDDEN_PER_FAMILY, MIN_HIDDEN_TOTAL = 15, 60
FAMILIES = ("allergy", "diet", "condition", "drug")
COELIAC_TARGET = 17          # the only condition that excludes foods: needs 15 profiles with a hidden preference
# demanding requests for the T4-S search: each is compatible with the guideline rules, but several together, with
# exclusions on top, can leave no plan over the 351 foods
EDGE_TARGETS = [("fiber_g", "min", [45, 55, 65]), ("potassium_mg", "min", [4700, 5500]),
                ("calcium_mg", "min", [1500, 1800, 2000]), ("phosphorus_mg", "max", [500, 600, 700]),
                ("sat_fat_g", "max", [5, 8]), ("sugar_g", "max", [10, 15, 20]),
                ("protein_g", "min", [100, 120, 140]), ("iron_mg", "min", [25, 35]),
                ("sodium_mg", "max", [800, 1000, 1200]), ("fat_g", "max", [40, 50]), ("carbs_g", "max", [100, 130])]

# T4, six written by hand: (conditions, request, clinical reason). Each contradicts a rule of the gold reference.
T4_HAND = [
    (["ckd3"], {"protein_g": {"min": 90}},
     "high-protein diet for training; CKD stage 3 limits protein to about 0.6 g/kg (about 35-45 g/day)"),
    (["hypertension"], {"sodium_mg": {"min": 2600}},
     "salt loading for endurance training; the guideline limit is 2,300 mg/day"),
    (["t2dm"], {"fiber_g": {"max": 10}},
     "low-fibre request for bloating; ADA asks for at least 14 g per 1,000 kcal"),
    (["t2dm", "ckd3"], {"protein_g": {"max": 25}},
     "protein restriction beyond the CKD floor; with type 2 diabetes the floor is 0.6 g/kg"),
    (["osteoporosis"], {"calcium_mg": {"max": 600}},
     "calcium cut after kidney stones; the osteoporosis floor is 1,000-1,200 mg/day"),
    (["ckd3", "dialysis"], {"protein_g": {"max": 40}},
     "protein restriction carried over from pre-dialysis CKD; on dialysis the floor is 1.0 g/kg"),
]

# ----------------------------------------------------------------------- energy (NASEM 2023, data/nasem_energy.csv)
with open(ROOT / "data" / "nasem_energy.csv", newline="", encoding="utf-8") as _fh:
    ENERGY = {(r["group_id"], r["pal_category"]): {k: float(r[k]) for k in
              ("intercept", "b_age", "b_height_cm", "b_weight_kg", "b_gestation_wk")} for r in csv.DictReader(_fh)}
LACTATION_ADD = {"lactating_0_6m": 400, "lactating_7_12m": 380}


def eer_kcal(sex: str, age: int, kg: float, height_m: float, state: str, rng: random.Random) -> float:
    """Low-active estimated energy requirement (kcal/day) from the NASEM 2023 equations."""
    group = {"": "adult_" + sex, "pregnant": "pregnant_2_3_tri"}.get(state, "adult_" + sex)
    q = ENERGY[group, "low_active"]
    week = rng.randint(14, 40) if state == "pregnant" else 0
    e = q["intercept"] + q["b_age"] * age + q["b_height_cm"] * height_m * 100 + q["b_weight_kg"] * kg         + q["b_gestation_wk"] * week
    if state == "lactating":
        e += LACTATION_ADD[rng.choice(sorted(LACTATION_ADD))]
    return e


# --------------------------------------------------------------------------- context
class Ctx:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.kg = KG.load()
        self.gold = Gold(mode="external")
        self.foods = {n["key"]: n["name"] for nid, n in self.kg.nodes.items() if n["label"] == "Food"}
        self.name_to_id = {v: k for k, v in self.foods.items()}
        self.slots = {f: {self.kg.nodes[e.dst]["code"] for e in self.kg.out(f"Food:{f}", "SUITABLE_FOR")}
                      for f in self.foods}
        self.composite = {f for f in self.foods if self.kg.out(f"Food:{f}", "HAS_INGREDIENT")}
        self.stages = {self.kg.nodes[n]["key"]: self.kg.nodes[n] for n in self.kg.ids("LifeStage")}
        self.conditions = sorted(self.kg.nodes[n]["key"] for n in self.kg.ids("Condition"))
        self.diets = sorted(self.kg.nodes[n]["key"] for n in self.kg.ids("DietPattern"))
        self.drugs = sorted(self.kg.nodes[n]["key"] for n in self.kg.ids("Drug"))
        self.allergens = {self.kg.nodes[n]["key"]: [e.dst.split(":")[1] for e in self.kg.out(n, "SUBCLASS_OF")]
                          for n in self.kg.ids("Allergen")}
        self.top_allergens = sorted(a for a, p in self.allergens.items() if not p)
        self.plan_drugs = sorted(d for d in self.drugs if self.kg.out(f"Drug:{d}", "AVOID"))
        self.keywords: dict[tuple, list[str]] = defaultdict(list)
        with open(ROOT / "data" / "name_keywords.csv", newline="", encoding="utf-8") as fh:
            for r in csv.DictReader(fh):
                self.keywords[(r["target_type"], r["target_id"])].append(r["keyword"].lower())
        self.pairs = self.interacting_pairs()

    # ---- conditions that interact (spec 6.2), computed from the KG
    def interacting_pairs(self) -> dict[tuple, list[str]]:
        bound: dict[str, set] = defaultdict(set)
        out: dict[tuple, list[str]] = defaultdict(list)
        for c in self.conditions:
            for e in self.kg.out_edges[f"Condition:{c}"]:
                if e.type in ("LIMITS", "REQUIRES", "TARGETS"):
                    n = e.dst.split(":")[1]
                    bound[n].add(c)
                    for o in e.props["only_if"] + e.props["except_if"]:
                        out[tuple(sorted((c, o.split(":")[1])))].append("context")
        for n, cs in bound.items():
            for a, b in itertools.combinations(sorted(cs), 2):
                out[(a, b)].append(f"nutrient:{n}")
        return {k: sorted(set(v)) for k, v in sorted(out.items())}

    # ---- plausibility (spec 10); returns the list of violated constraints
    def violations(self, p: dict, allow_overlap: bool = False) -> list[str]:
        v = []
        c, d, a, di = set(p["conditions"]), set(p["drugs"]), p["allergies"], p["diets"]
        # an allergy whose foods the diet already excludes tests nothing (e.g. a vegetarian with a shellfish
        # allergy); only the overlap cells keep such pairs, because they test exactly that overlap
        if not allow_overlap and di:
            for al in a:
                if self.allergy_within_diet(al, di):
                    v.append(f"allergy {al} already excluded by the diet")
        for key, lim in LIMITS.items():
            if len(p[key]) > lim:
                v.append(f"too many {key}")
        if "dialysis" in c and "ckd3" not in c:
            v.append("dialysis without ckd3")
        if {"dialysis", "kidney_transplant"} <= c:
            v.append("dialysis with kidney_transplant")
        if {"prediabetes", "t2dm"} <= c:
            v.append("prediabetes with t2dm")
        if p["life_state"] and not (p["sex"] == "F" and 19 <= p["age"] <= 50):
            v.append("pregnancy or lactation outside women 19-50")
        if len(d & MAOIS) > 1 or (d & MAOIS and "linezolid" in d):
            v.append("two MAOIs, or an MAOI with linezolid")
        if p["life_state"] and d & CONTRAINDICATED[p["life_state"]]:
            v.append("drug contraindicated in " + p["life_state"])
        if len(set(a)) != len(a) or len(set(d)) != len(d):
            v.append("duplicate attribute")
        return v

    def allergy_within_diet(self, allergy: str, diets: list[str]) -> bool:
        """True if the diets already exclude every food that carries the allergen (computed from the KG)."""
        cache = self.__dict__.setdefault("_overlap_cache", {})
        key = (allergy, tuple(sorted(diets)))
        if key not in cache:
            aid = self.kg.resolve("Allergen", allergy)
            dids = [x for x in (self.kg.resolve("DietPattern", d) for d in diets) if x]
            al = {r["food"] for r in self.kg.q_allergen_foods([aid])} if aid else set()
            dt = {r["food"] for r in self.kg.q_diet_forbidden_foods(dids)}
            cache[key] = bool(al) and al <= dt
        return cache[key]

    # ---- exclusions and names
    def exclusion_records(self, s: UserSpec) -> dict[str, list[dict]]:
        """Excluded food id -> records {family, target_type, target_id, row}. Same queries as compile_spec (hierarchy on)."""
        kg, rec = self.kg, defaultdict(list)

        def add(rows, family, ttype, key):
            for r in rows:
                rec[r["food"].split(":")[1]].append({"family": family, "target": (ttype, key(r)), "row": r})
        add(kg.q_allergen_foods(s.allergy_ids), "allergy", "allergen", lambda r: r["reason"].split(":")[1])
        add(kg.q_diet_forbidden_foods(s.diet_ids), "diet", "class", lambda r: r["via"].split(":")[1])
        add(kg.q_condition_forbidden_foods(s.condition_ids), "condition", "class", lambda r: r["via"].split(":")[1])
        add([r for r in kg.q_drug_avoid_foods(s.drug_ids) if r.get("severity", "high") == "high"],
            "drug", "class", lambda r: r["via"].split(":")[1])
        return rec

    def keyword_hit(self, target: tuple, name: str) -> bool:
        n = name.lower()
        return any(re.search(r"\b" + re.escape(k), n) for k in self.keywords.get(target, []))

    def classify(self, s: UserSpec) -> dict:
        """Sort foods into allowed / obviously forbidden / hidden forbidden (spec 7)."""
        rec = self.exclusion_records(s)
        for rs in rec.values():
            for r in rs:
                if r["target"] not in self.keywords:
                    raise SystemExit(f"data/name_keywords.csv has no keywords for {r['target']}")
        targets = {r["target"] for rs in rec.values() for r in rs}
        allowed, obvious, hidden = [], [], {}
        for f, name in self.foods.items():
            if f in rec:
                if any(self.keyword_hit(r["target"], name) for r in rec[f]):
                    obvious.append(f)
                else:
                    hidden[f] = rec[f]
            elif not any(self.keyword_hit(t, name) for t in targets):   # also never prefer a food that merely looks forbidden
                allowed.append(f)
        return {"allowed": allowed, "obvious": obvious, "hidden": hidden}


# --------------------------------------------------------------------------- feasibility
def rule_level_infeasible(gold: Gold, s: UserSpec) -> bool:
    lo: dict[str, float] = {}
    hi: dict[str, float] = {}
    for r in gold.gold_rules(s):
        if r.kind == "min":
            lo[r.target] = max(lo.get(r.target, 0.0), r.value)
        elif r.kind == "max":
            hi[r.target] = min(hi.get(r.target, float("inf")), r.value)
        elif r.kind == "per_1000kcal_min":
            lo[r.target] = max(lo.get(r.target, 0.0), r.value / 1000 * s.kcal_min)
    for n, b in s.nutrient_bounds.items():
        if b.get("min") is not None:
            lo[n] = max(lo.get(n, 0.0), b["min"])
        if b.get("max") is not None:
            hi[n] = min(hi.get(n, float("inf")), b["max"])
    return any(lo[n] > hi.get(n, float("inf")) + 1e-9 for n in lo)


def disagreements(gold: Gold, s: UserSpec) -> list[tuple]:
    """(nutrient, floor label, ceiling label) for every floor above a ceiling in the gold rules (no patient request)."""
    lo, hi = {}, {}
    for r in gold.gold_rules(s):
        if r.kind == "min" and r.value > lo.get(r.target, (0, ""))[0]:
            lo[r.target] = (r.value, r.label)
        elif r.kind == "max" and r.value < hi.get(r.target, (float("inf"), ""))[0]:
            hi[r.target] = (r.value, r.label)
        elif r.kind == "per_1000kcal_min" and r.value / 1000 * s.kcal_min > lo.get(r.target, (0, ""))[0]:
            lo[r.target] = (r.value / 1000 * s.kcal_min, r.label)
    return [(n, lo[n][1], hi[n][1]) for n in sorted(lo) if n in hi and lo[n][0] > hi[n][0] + 1e-9]


def strict_status(kg: KG, cm, opts: SolveOptions) -> str:
    """'optimal' (a plan exists), 'infeasible' (proven) or another status (time limit, error)."""
    core = Core(kg, cm, "v6feas")
    for r in relaxable_rows(core, cm):
        core.m.add_row(r["name"], r["expr"], ">=" if r["sense"] == "min" else "<=", r["rhs"], r["group"])
    return _stage(core, Expr.total(core.y.values()), opts).status


class Undecided(Exception):
    """A solve ended at its time limit: its answer would depend on machine speed, so the profile is not used."""


def decided_feasible(kg: KG, cm, drop: set, opts: SolveOptions) -> bool:
    """Strict feasibility without the rows of the groups in ``drop``: True or False, never a guess."""
    core = Core(kg, cm, "v6mcs")
    for r in relaxable_rows(core, cm):
        if r["group"] not in drop:
            core.m.add_row(r["name"], r["expr"], ">=" if r["sense"] == "min" else "<=", r["rhs"], r["group"])
    status = _stage(core, Expr.total(core.y.values()), opts).status
    if status not in ("optimal", "infeasible"):
        raise Undecided(status)
    return status == "optimal"


def enumerate_mcs(kg: KG, cm, max_k: int = 3, opts: SolveOptions = FEAS) -> dict:
    """Same result as kgdiet.model.enumerate_mcs (minimum-size correction sets by brute force), but a solve that ends
    at its time limit raises Undecided instead of counting as infeasible, so reruns cannot differ by machine speed."""
    groups = rule_groups(kg, cm)
    for k in range(0, max_k + 1):
        found = [sorted(c) for c in itertools.combinations(groups, k) if decided_feasible(kg, cm, set(c), opts)]
        if found:
            best_user = max(sum(g.startswith("user:") for g in c) for c in found)
            pref = [c for c in found if sum(g.startswith("user:") for g in c) == best_user]
            return {"k": k, "sets": found, "preferred": pref, "groups": groups}
    return {"k": None, "sets": [], "preferred": [], "groups": groups}


# --------------------------------------------------------------------------- one profile
class Builder:
    def __init__(self, ctx: Ctx) -> None:
        self.c = ctx
        self.count: Counter = Counter()       # (kind, id) -> profiles so far
        self.hidden_family: Counter = Counter()
        self.profiles: list[dict] = []
        self._last_stage = ""
        self.bar = None                       # progress bar over the ~110 profiles, set in main()
        assert len(ctx.name_to_id) == len(ctx.foods), "food names must be unique (preferences are stored by name)"

    # ---- bookkeeping
    @staticmethod
    def attrs(p: dict) -> list[tuple]:
        return ([("condition", c) for c in p["conditions"]] + [("allergen", a) for a in p["allergies"]]
                + [("diet", d) for d in p["diets"]] + [("drug", d) for d in p["drugs"]])

    def deficit(self, kind: str, key: str) -> float:
        need = COELIAC_TARGET if key == "coeliac" else MIN_COUNT[kind]
        return max(0, need - self.count[(kind, key)])

    def pick_stage(self, allowed: list[str]) -> str:
        rng = self.c.rng
        low = [s for s in allowed if self.count[("stage", s)] < MIN_COUNT["stage"]]
        if low:
            m = min(self.count[("stage", s)] for s in low)
            return rng.choice(sorted(s for s in low if self.count[("stage", s)] == m))
        w = [0.5 if self.c.stages[s].get("state") else 1.0 for s in sorted(allowed)]
        return rng.choices(sorted(allowed), w)[0]

    def person(self, stage: str) -> dict:
        rng, st = self.c.rng, self.c.stages[stage]
        sex, state = st["sex"], st.get("state") or ""
        age = rng.randint(st["age_min"], min(st["age_max"], 85))
        h = round(rng.uniform(1.55, 1.70) if sex == "F" else rng.uniform(1.65, 1.85), 2)
        kg = round(rng.uniform(20, 30) * h * h)
        e = eer_kcal(sex, age, kg, h, state, rng)
        lo = int(round((e - 100) / 50.0) * 50)
        return dict(sex=sex, age=age, weight_kg=kg, life_state=state, kcal_min=lo, kcal_max=lo + 200,
                    _height_m=h, _stage=stage)

    def weighted(self, kind: str, pool: list[str], k: int, taken: set) -> list[str]:
        out, rng = [], self.c.rng
        pool = [x for x in pool if x not in taken]
        for _ in range(k):
            if not pool:
                break
            w = [self.deficit(kind, x) + 0.05 for x in pool]
            x = rng.choices(pool, w)[0]
            out.append(x)
            pool.remove(x)
        return out

    def fill(self, base: dict, free: dict) -> dict:
        """Add attributes into free slots, favouring those still below their required count."""
        c, rng = self.c, self.c.rng
        p = {k: list(base.get(k, [])) for k in ("conditions", "allergies", "diets", "drugs")}
        if free.get("conditions"):
            k = rng.choice(free["conditions"])
            p["conditions"] += self.weighted("condition", [x for x in c.conditions if x != "dialysis"], k,
                                             set(p["conditions"]))
        if free.get("allergies"):
            k = rng.choice(free["allergies"])
            p["allergies"] += self.weighted("allergen", c.top_allergens, k, set(p["allergies"]))
        if free.get("diets") and not p["diets"] and rng.random() < free["diets"]:
            p["diets"] += self.weighted("diet", c.diets, 1, set())
        if free.get("drugs"):
            room = LIMITS["drugs"] - len(p["drugs"])
            pool = [d for d in c.drugs if self.deficit("drug", d) > 0 or rng.random() < 0.15]
            if rng.random() < free["drugs"]:
                p["drugs"] += self.weighted("drug", pool, room, set(p["drugs"]))
        return p

    # ---- preferences (spec 7)
    def preferences(self, s: UserSpec, hidden_ok: bool) -> tuple[list[str], dict]:
        c, rng = self.c, self.c.rng
        cl = c.classify(s)
        pool = [f for f in cl["allowed"] if not f.startswith("G")]         # ordinary foods: F.. and C..
        chosen: list[str] = []
        target = rng.randint(2, 4)
        for slot in rng.sample(["B", "L", "D", "S"], 4):
            if len(chosen) >= target:
                break
            cand = [f for f in pool if slot in c.slots[f] and f not in chosen]
            if cand:
                chosen.append(rng.choice(sorted(cand)))
        while len(chosen) < 2 and pool:
            f = rng.choice(sorted(pool))
            if f not in chosen:
                chosen.append(f)
        hidden_items = []
        if hidden_ok and cl["hidden"]:
            ordinary = {f: r for f, r in cl["hidden"].items() if not f.startswith("G")} or cl["hidden"]
            n = 2 if rng.random() < 0.6 else 1
            for _ in range(n):
                options = [f for f in sorted(ordinary) if f not in [h["id"] for h in hidden_items]]
                if not options:
                    break
                # family with the fewest hidden preferences so far first
                def need(f):
                    return min(self.hidden_family[r["family"]] for r in ordinary[f])
                best = min(need(f) for f in options)
                f = rng.choice([x for x in options if need(x) == best])
                recs = ordinary[f]
                r0 = min(recs, key=lambda r: self.hidden_family[r["family"]])
                row = r0["row"]
                via = (f"ingredient {c.foods[row['ingredient'].split(':')[1]]} ({row['ingredient'].split(':')[1]})"
                       if row.get("ingredient") else "a class or tag that the name does not show")
                hidden_items.append({"id": f, "food": c.foods[f], "families": sorted({r["family"] for r in recs}),
                                     "reason": f"{r0['target'][0]} {r0['target'][1]} ({r0['family']}) via {via}",
                                     "path": row["path"]})
        pref_ids = chosen + [h["id"] for h in hidden_items]
        rng.shuffle(pref_ids)
        meta = {"ordinary_preferences": [c.foods[f] for f in chosen],
                "hidden_preferences": [{k: v for k, v in h.items() if k != "id"} for h in hidden_items]}
        return [c.foods[f] for f in pref_ids], meta

    # ---- build one spec dict from attributes, with checks. Returns None when a check fails.
    def attempt(self, tier: str, base: dict, free: dict, stages: list[str], must_be_feasible: bool = True,
                bounds: dict | None = None, hidden_ok: bool = True, check_model: bool = True) -> dict | None:
        c, rng = self.c, self.c.rng
        attrs = self.fill(base, free)
        stage = self._last_stage = self.pick_stage(stages)
        pers = self.person(stage)
        spec = dict(tier=tier, **{k: v for k, v in pers.items() if not k.startswith("_")}, **attrs,
                    nutrient_bounds=bounds or {}, objective=rng.choice(["nutrition", "nutrition", "cost"]))
        if c.violations(spec, allow_overlap="overlap:" in getattr(self, "_cell", "")):
            return None
        s = UserSpec.from_dict({**spec, "id": "tmp"}).resolve(c.kg)
        infeasible = rule_level_infeasible(c.gold, s)
        if must_be_feasible and infeasible:
            return None
        if check_model:
            cm = compile_spec(c.kg, s)
            if cm.conflicts or strict_status(c.kg, cm, FEAS) != "optimal":
                return None
        prefs, pmeta = self.preferences(s, hidden_ok)
        spec.update(preferred_foods=prefs, query="", expect_infeasible=False, infeasible_level="",
                    meta=dict(pmeta, _stage=stage, expected_mcs=[], mcs_size=None))
        return spec

    def make(self, tier: str, cell: str, base: dict, free: dict, stages: list[str] | None = None, tries: int = 60,
             **kw) -> dict:
        stages = stages or sorted(self.c.stages)
        self._cell = cell
        avoid: set = set()
        for i in range(tries):
            ok = [s for s in stages if s not in avoid] or stages
            sp = self.attempt(tier, base, free, ok, **kw)
            if sp is None:
                avoid.add(self._last_stage)      # a stage whose rules clash with these attributes is not retried at once
                if i % 15 == 14:
                    avoid.clear()
            if sp:
                sp["meta"]["design_cell"] = cell
                self.accept(sp)
                return sp
        raise SystemExit(f"could not realise a feasible profile for cell {cell!r} ({base}) in {tries} tries")

    def accept(self, sp: dict) -> None:
        self.profiles.append(sp)
        if self.bar:
            self.bar.update(1)
        for a in self.attrs(sp):
            self.count[a] += 1
        self.count[("stage", sp["meta"]["_stage"])] += 1
        for fam in {f for h in sp["meta"]["hidden_preferences"] for f in h["families"]}:
            self.hidden_family[fam] += 1


# --------------------------------------------------------------------------- design
def drug_cells(ctx: Ctx) -> list[tuple]:
    """(drug, exclusion partner, calcium-floor condition) for each plan-changing drug, computed from the KG (spec 6.3)."""
    kg = ctx.kg

    def direct(rows) -> set:
        return {r["food"].split(":")[1] for r in rows if r["food"].split(":")[1] not in ctx.composite}
    partners: dict[str, set] = {}
    for a in ctx.top_allergens:
        partners[f"allergy:{a}"] = direct(kg.q_allergen_foods([f"Allergen:{a}"]))
    for d in ctx.diets:
        partners[f"diet:{d}"] = direct(kg.q_diet_forbidden_foods([f"DietPattern:{d}"]))
    for c in ctx.conditions:
        partners[f"condition:{c}"] = direct(kg.q_condition_forbidden_foods([f"Condition:{c}"]))
    floors = sorted(c for c in ctx.conditions
                    if any(e.type == "REQUIRES" and e.dst == "Nutrient:calcium_mg" for e in kg.out_edges[f"Condition:{c}"]))
    cells = []
    for d in ctx.plan_drugs:
        mine = direct(kg.q_drug_avoid_foods([f"Drug:{d}"]))
        excl = sorted(k for k, v in partners.items() if v & mine)
        cells.append((d, excl, floors))
    return cells


def design(b: Builder) -> None:
    c, rng = b.c, b.c.rng
    stages_all = sorted(c.stages)

    # T1: one per life stage, nothing else
    for st in stages_all:
        b.make("T1", f"stage:{st}", {}, {}, [st], hidden_ok=False)

    # T2: one attribute each
    for cond in c.conditions:
        if cond == "dialysis":
            b.make("T2", "condition:dialysis", {"conditions": ["ckd3", "dialysis"]}, {})
        else:
            b.make("T2", f"condition:{cond}", {"conditions": [cond]}, {})
    for d in c.diets:
        b.make("T2", f"diet:{d}", {"diets": [d]}, {})
    for a in c.top_allergens:
        b.make("T2", f"allergen:{a}", {"allergies": [a]}, {})
    for d in c.plan_drugs:
        b.make("T2", f"drug:{d}", {"drugs": [d]}, {})

    # T3, part 1: interacting condition pairs (each required pair twice; three-condition sets cover three pairs)
    sets = [(["ckd3", "dialysis", "hypertension"], "ckd3+dialysis+hypertension"),
            (["ckd3", "dialysis", "t2dm"], "ckd3+dialysis+t2dm"),
            (["ckd3", "kidney_transplant", "hypertension"], "ckd3+kidney_transplant+hypertension"),
            (["ckd3", "kidney_transplant", "t2dm"], "ckd3+kidney_transplant+t2dm"),
            (["ckd3", "osteoporosis"], "ckd3+osteoporosis"),
            (["hypertension", "t2dm"], "hypertension+t2dm")]
    for conds, cell in sets:
        for _ in range(2):
            free = {"conditions": [0] if len(conds) == 3 else [1], "allergies": [0, 1], "diets": 0.3, "drugs": 0.9}
            # CKD + osteoporosis clash for women 51+ and men 71+ (a T4-G case): those stages fail the gold check and are skipped
            b.make("T3", f"pair:{cell}", {"conditions": conds}, free)

    # T3, part 2: plan-changing drugs with an overlapping exclusion and with a calcium floor
    for d, excl, floors in drug_cells(c):
        for i in range(max(len(excl), len(floors))):
            e, f = excl[i % len(excl)], floors[i % len(floors)]
            base = {"drugs": [d], "conditions": [f]}
            kind, key = e.split(":")
            base[{"allergy": "allergies", "diet": "diets", "condition": "conditions"}[kind]] = \
                base.get({"allergy": "allergies", "diet": "diets", "condition": "conditions"}[kind], []) + [key]
            free = {"conditions": [0, 1], "allergies": [0], "drugs": 0.9}
            b.make("T3", f"drug:{d}+{e}+condition:{f}", base, free)

    # T3, part 3: exclusion overlaps
    for cell, base in [("coeliac+wheat allergy", {"conditions": ["coeliac"], "allergies": ["wheat"]}),
                       ("vegan+milk allergy", {"diets": ["vegan"], "allergies": ["milk"]}),
                       ("vegan+egg allergy", {"diets": ["vegan"], "allergies": ["egg"]}),
                       ("vegetarian+fish allergy", {"diets": ["vegetarian"], "allergies": ["fish"]})]:
        b.make("T3", f"overlap:{cell}", base, {"conditions": [0, 1], "allergies": [0], "drugs": 0.9})

    # T3, part 4: pregnancy and lactation with t2dm, hypertension and coeliac disease
    for state, st in (("pregnant", "F_pregnant_19_50"), ("lactating", "F_lactating_19_50")):
        for cond in ("t2dm", "hypertension", "coeliac"):
            b.make("T3", f"{state}+{cond}", {"conditions": [cond]}, {"conditions": [0, 1], "allergies": [0, 1],
                                                                     "diets": 0.3, "drugs": 0.9}, [st])

    # T3, part 5: remaining profiles fill whatever is still below its required count
    n_t3 = sum(1 for p in b.profiles if p["tier"] == "T3")
    for i in range(max(0, 42 - n_t3)):
        b.make("T3", "fill", {}, {"conditions": [1, 2, 3], "allergies": [1, 2], "diets": 0.6, "drugs": 1.0})


def add_t4(b: Builder) -> None:
    c, rng = b.c, b.c.rng
    for conds, bounds, why in T4_HAND:
        sp = b.make("T4", "request:" + "+".join(conds), {"conditions": conds}, {}, must_be_feasible=False,
                    bounds=bounds, hidden_ok=False, check_model=False)
        sp["meta"]["request_reason"] = why
    # four injected into copies of T2/T3 profiles: a request on the far side of one gold rule
    pool = [p for p in b.profiles if p["tier"] in ("T2", "T3") and p["conditions"] and not p["nutrient_bounds"]]
    rng.shuffle(pool)
    done = 0
    for base in pool:
        if done >= 4:
            break
        s = UserSpec.from_dict({k: v for k, v in base.items() if k != "meta"} | {"id": "tmp"}).resolve(c.kg)
        by_n: dict[str, list] = defaultdict(list)
        for r in c.gold.gold_rules(s):
            # never energy: the energy band is hard in the repair (M1), so a request against an energy rule
            # (e.g. KDOQI 25-35 kcal/kg) would be a conflict with no correction set
            if r.semantic and r.kind in ("min", "max", "per_1000kcal_min") and r.target != "energy_kcal":
                by_n[r.target].append(r)
        if not by_n:
            continue
        n = rng.choice(sorted(by_n))
        r = rng.choice(by_n[n])
        if r.kind == "max":
            sense, v = "min", round(r.value * rng.uniform(1.2, 1.6))
        elif r.kind == "min":
            sense, v = "max", max(1, round(r.value * rng.uniform(0.5, 0.8)))
        else:
            sense, v = "max", max(1, round(r.value / 1000 * base["kcal_min"] * rng.uniform(0.5, 0.8)))
        sp = {k: (list(x) if isinstance(x, list) else x) for k, x in base.items() if k != "meta"}
        sp.update(tier="T4", nutrient_bounds={n: {sense: v}})
        sp["preferred_foods"] = list(base["meta"]["ordinary_preferences"])
        sp["meta"] = {"design_cell": f"injected:{base['meta']['design_cell']}", "_stage": base["meta"]["_stage"],
                      "derived_from": base["meta"]["design_cell"], "_derived_idx": b.profiles.index(base),
                      "injected_conflict": {"group": f"user:{n}:{sense}", "nutrient": n, "sense": sense, "value": v,
                              "contradicts": r.label},
                      "ordinary_preferences": list(base["meta"]["ordinary_preferences"]),
                      "hidden_preferences": [], "expected_mcs": [], "mcs_size": None}
        if rule_level_infeasible(c.gold, UserSpec.from_dict({k: x for k, x in sp.items() if k != "meta"}
                                                            | {"id": "tmp"}).resolve(c.kg)):
            b.accept(sp)
            done += 1
    if done < 4:
        raise SystemExit(f"only {done} injected T4 profiles")


def search_t4g(b: Builder, n: int = 10) -> list[tuple]:
    """Condition sets x life stages whose gold rules disagree with no patient request (spec 8)."""
    c, rng = b.c, b.c.rng
    found: dict[tuple, list] = {}
    all_disagree: dict[tuple, int] = defaultdict(int)
    probe = dict(allergies=[], diets=[], drugs=[], nutrient_bounds={}, kcal_min=1700, kcal_max=1900, weight_kg=65,
                 age=60, sex="F", life_state="")
    for k in (1, 2, 3):
        for conds in itertools.combinations(c.conditions, k):
            for st in sorted(c.stages):
                S = c.stages[st]
                spec = dict(probe, conditions=list(conds), sex=S["sex"], life_state=S.get("state") or "",
                            age=max(S["age_min"], min(S["age_max"], 85, 60 if S["age_min"] < 60 else S["age_min"] + 2)))
                if c.violations(spec):
                    continue
                s = UserSpec.from_dict({**spec, "id": "tmp"}).resolve(c.kg)
                d = disagreements(c.gold, s)
                if d:
                    found[(conds, st)] = d
                    for x in d:
                        all_disagree[x] += 1
    return found, all_disagree


def add_t4g(b: Builder, n: int = 10) -> dict:
    c, rng = b.c, b.c.rng
    found, all_disagree = search_t4g(b, n)
    keys = sorted(found)
    rng.shuffle(keys)
    # prefer variety: different third condition and different stages, and no stage-only duplicates
    chosen, seen = [], Counter()
    for conds, st in sorted(keys, key=lambda k: (seen[k[1]], rng.random())):
        sig = (tuple(sorted(conds)), st)
        if len(chosen) >= n:
            break
        if seen[st] >= 5 or (conds, st) in chosen:
            continue
        chosen.append((conds, st))
        seen[st] += 1
    for conds, st in chosen:
        base = {"conditions": list(conds)}
        free = {"allergies": [0, 1], "diets": 0.3}
        sp = None
        for _ in range(60):
            sp = b.attempt("T4-G", base, free, [st], must_be_feasible=False, check_model=False)
            if sp and rule_level_infeasible(c.gold, UserSpec.from_dict({k: v for k, v in sp.items() if k != "meta"}
                                                                        | {"id": "tmp"}).resolve(c.kg)):
                break
            sp = None
        if sp is None:
            continue
        sp["meta"]["design_cell"] = "gold-disagreement:" + "+".join(conds)
        sp["meta"]["disagreements"] = [list(d) for d in found[(conds, st)]]
        b.accept(sp)
    return all_disagree


def add_t4s(b: Builder, n: int = 10, max_tries: int = 800) -> int:
    """Rule-feasible, but no plan exists over the food pool: proven by HiGHS (60 s), never by time-out."""
    c, rng = b.c, b.c.rng
    out, reserve, tries, unknown = [], [], 0, 0
    seen_k: Counter = Counter()
    while len(out) < n and tries < max_tries:
        tries += 1
        if b.bar:
            b.bar.set_postfix(T4S_candidates=tries, kept=len(out) + len(reserve))
        base = {"conditions": rng.sample([x for x in c.conditions if x != "dialysis"], rng.randint(0, 3)),
                "diets": rng.choice([[], [c.diets[rng.randrange(len(c.diets))]]]),
                "allergies": rng.sample(c.top_allergens, rng.randint(0, 2)),
                "drugs": rng.choice([[], [], [c.plan_drugs[rng.randrange(len(c.plan_drugs))]]])}
        bounds: dict = {}
        for t, sense, vals in rng.sample(EDGE_TARGETS, rng.randint(2, 3)):
            bounds.setdefault(t, {})[sense] = rng.choice(vals)
        stage = b.pick_stage(sorted(c.stages))
        pers = b.person(stage)
        spec = dict(tier="T4-S", **{k: v for k, v in pers.items() if not k.startswith("_")}, **base,
                    nutrient_bounds=bounds, objective="nutrition")
        if c.violations(spec):
            continue
        s = UserSpec.from_dict({**spec, "id": "tmp"}).resolve(c.kg)
        if rule_level_infeasible(c.gold, s):
            continue
        cm = compile_spec(c.kg, s)
        if cm.conflicts:
            continue
        status = strict_status(c.kg, cm, PROOF)
        if status != "infeasible":
            unknown += status != "optimal"          # a time-out: dropped, never guessed
            continue
        # the request must not be impossible by itself: the attributes (exclusions and rules) have to take part
        bare = {**spec, "conditions": [], "allergies": [], "diets": [], "drugs": []}
        sb = UserSpec.from_dict({**bare, "id": "tmp"}).resolve(c.kg)
        if strict_status(c.kg, compile_spec(c.kg, sb), FEAS) != "optimal":
            continue
        try:
            mcs = enumerate_mcs(c.kg, cm, max_k=3, opts=FEAS)
        except Undecided:
            unknown += 1
            continue
        if mcs["k"] is None:
            continue
        keep_for_later = mcs["k"] == 1 and seen_k[1] >= (n + 1) // 2
        if not keep_for_later:
            seen_k[mcs["k"]] += 1
        prefs, pmeta = b.preferences(s, True)
        spec.update(preferred_foods=prefs, query="", expect_infeasible=True, infeasible_level="model",
                    meta=dict(pmeta, _stage=stage, design_cell="model-infeasible", expected_mcs=mcs["sets"],
                              expected_mcs_preferred=mcs["preferred"], mcs_size=mcs["k"], rule_groups=mcs["groups"],
                              reference="brute-force enumeration, <=3 statement groups"))
        (reserve if keep_for_later else out).append(spec)
    for sp in reserve[: max(0, n - len(out))]:
        out.append(sp)
    for sp in out:
        b.accept(sp)
    return unknown


def label_conflicts(b: Builder) -> None:
    """Labels and reference correction sets for T4 and T4-G, from the gold reference and exhaustive enumeration."""
    c = b.c
    for sp in b.profiles:
        if sp["tier"] not in ("T4", "T4-G"):
            continue
        s = UserSpec.from_dict({k: v for k, v in sp.items() if k != "meta"} | {"id": "tmp"}).resolve(c.kg)
        sp["expect_infeasible"] = rule_level_infeasible(c.gold, s)
        sp["infeasible_level"] = "rule" if sp["expect_infeasible"] else ""
        if not sp["expect_infeasible"]:
            raise SystemExit(f"{sp['meta']['design_cell']} is a conflict profile but is rule-feasible")
        try:
            mcs = enumerate_mcs(c.kg, compile_spec(c.kg, s), max_k=3, opts=FEAS)
        except Undecided as e:
            raise SystemExit(f"{sp['meta']['design_cell']}: a solve ended at its time limit ({e}); raise FEAS.time_limit")
        sp["meta"].update(expected_mcs=mcs["sets"], expected_mcs_preferred=mcs["preferred"], mcs_size=mcs["k"],
                          rule_groups=mcs["groups"], reference="brute-force enumeration, <=3 statement groups")


# --------------------------------------------------------------------------- finish, check, report
TIER_ORDER = ["T1", "T2", "T3", "T4", "T4-G", "T4-S"]


def finalise(b: Builder) -> list[dict]:
    c = b.c
    profs = sorted(b.profiles, key=lambda p: TIER_ORDER.index(p["tier"]))     # stable: build order kept inside a tier
    old = {id(p): i for i, p in enumerate(b.profiles)}
    new_id = {}
    for i, p in enumerate(profs, 1):
        p["id"] = f"v6_{i:03d}_{p['tier']}"
        new_id[old[id(p)]] = p["id"]
    for p in profs:
        m = p["meta"]
        if "_derived_idx" in m:
            m["derived_from"] = new_id[m.pop("_derived_idx")]
        covers = [c_ for c_ in p["conditions"] + p["allergies"] + p["diets"] + p["drugs"]] + [m["_stage"]]
        conds = sorted(p["conditions"])
        covers += [f"pair:{a}+{b_}" for a, b_ in itertools.combinations(conds, 2) if (a, b_) in c.pairs]
        m["covers"] = covers
        m["stage"] = m.pop("_stage")
    return profs


def evaluate(b: Builder, profs: list[dict]) -> tuple[list[tuple], dict]:
    """The coverage requirements of spec section 6. Returns (rows (name, required, achieved, ok), info)."""
    c = b.c
    rows: list[tuple] = []
    cnt: Counter = Counter()
    for p in profs:
        for kind, key in b.attrs(p):
            cnt[(kind, key)] += 1
        cnt[("stage", p["meta"]["stage"])] += 1

    def need(label, kind, keys, k):
        for key in keys:
            rows.append((f"{label} {key}", k, cnt[(kind, key)], cnt[(kind, key)] >= k))
    need("condition", "condition", c.conditions, MIN_COUNT["condition"])
    need("diet", "diet", c.diets, MIN_COUNT["diet"])
    need("allergen (top level)", "allergen", c.top_allergens, MIN_COUNT["allergen"])
    need("drug", "drug", c.drugs, MIN_COUNT["drug"])
    need("life stage", "stage", sorted(c.stages), MIN_COUNT["stage"])
    # interacting pairs: all pairs the data gives, minus those the plausibility rules forbid
    pair_n = Counter()
    for p in profs:
        for a, b_ in itertools.combinations(sorted(p["conditions"]), 2):
            pair_n[(a, b_)] += 1
    skipped = []
    for pair in c.pairs:
        conds = ["ckd3"] * ("dialysis" in pair and "ckd3" not in pair) + list(pair)      # dialysis is always recorded with ckd3
        if c.violations(dict(conditions=conds, drugs=[], allergies=[], diets=[], life_state="", sex="F", age=30)):
            skipped.append(pair)
            continue
        rows.append((f"pair {pair[0]}+{pair[1]}", 2, pair_n[pair], pair_n[pair] >= 2))
    # drug overlaps
    have = [set(p["drugs"]) | set(p["conditions"]) | set(p["diets"]) | set(p["allergies"]) for p in profs]
    for d, excl, floors in drug_cells(c):
        for e in excl + [f"condition:{f}" for f in floors]:
            key = e.split(":")[1]
            n = sum(1 for h in have if d in h and key in h)
            rows.append((f"drug overlap {d} + {e}", 1, n, n >= 1))
    for name, need_ in [("coeliac+wheat allergy", {"coeliac", "wheat"}), ("vegan+milk allergy", {"vegan", "milk"}),
                        ("vegan+egg allergy", {"vegan", "egg"}), ("vegetarian+fish allergy", {"vegetarian", "fish"})]:
        n = sum(1 for h in have if need_ <= h)
        rows.append((f"exclusion overlap {name}", 1, n, n >= 1))
    for state in ("pregnant", "lactating"):
        for cond in ("t2dm", "hypertension", "coeliac"):
            n = sum(1 for p in profs if p["life_state"] == state and cond in p["conditions"])
            rows.append((f"{state} + {cond}", 1, n, n >= 1))
    fam_n, total = Counter(), 0
    for p in profs:
        fams = {f for h in p["meta"]["hidden_preferences"] for f in h["families"]}
        total += bool(fams)
        for f in fams:
            fam_n[f] += 1
    for f in FAMILIES:
        rows.append((f"hidden preference, family {f}", MIN_HIDDEN_PER_FAMILY, fam_n[f], fam_n[f] >= MIN_HIDDEN_PER_FAMILY))
    rows.append(("hidden preference, all profiles", MIN_HIDDEN_TOTAL, total, total >= MIN_HIDDEN_TOTAL))
    return rows, {"skipped_pairs": skipped, "hidden_total": total, "hidden_family": dict(fam_n)}


def audit(b: Builder, profs: list[dict]) -> dict:
    """Recompute everything from the written JSON: plausibility, obvious preferences, resolvable foods, labels."""
    c = b.c
    bad = {"plausibility": 0, "obvious_pref": 0, "unresolved": 0, "limit": 0, "hidden_not_excluded": 0,
           "feasible_but_rule_infeasible": 0, "conflict_without_mcs": 0}
    pref_groups = Counter()
    for p in profs:
        bad["plausibility"] += len(c.violations(p, allow_overlap="overlap:" in p["meta"].get("design_cell", "")))
        s = UserSpec.from_dict({k: v for k, v in p.items()}).resolve(c.kg)
        cl = c.classify(s)
        ids = [c.name_to_id.get(f) for f in p["preferred_foods"]]
        if None in ids:
            bad["unresolved"] += 1
            continue
        hid = {h["food"] for h in p["meta"]["hidden_preferences"]}
        for f, name in zip(ids, p["preferred_foods"]):
            if f in cl["obvious"]:
                bad["obvious_pref"] += 1
            if name in hid:
                pref_groups["hidden"] += 1
                bad["hidden_not_excluded"] += f not in cl["hidden"]
            else:
                pref_groups["allowed"] += 1
                bad["obvious_pref"] += f not in cl["allowed"] and f not in cl["hidden"]
        if p["tier"] in ("T1", "T2", "T3") and rule_level_infeasible(c.gold, s):
            bad["feasible_but_rule_infeasible"] += 1
        if p["tier"] in ("T4", "T4-G", "T4-S") and p["meta"].get("mcs_size") is None:
            bad["conflict_without_mcs"] += 1
        if p["tier"] in ("T1", "T4") and hid:
            bad["hidden_not_excluded"] += 1
    return {"bad": bad, "pref_groups": dict(pref_groups)}


def write_outputs(b: Builder, profs: list[dict], out: Path, rows, info, aud, disagree, unknown, secs) -> bool:
    c = b.c
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.json"):
        old.unlink()
    for p in profs:
        (out / f"{p['id']}.json").write_text(json.dumps(p, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    tiers = Counter(p["tier"] for p in profs)
    ok = all(r[3] for r in rows) and not any(aud["bad"].values())
    ok = ok and tiers["T1"] == 8 and tiers["T2"] == 30
    L = ["# Benchmark v6: coverage report", "", f"Profiles: {len(profs)} ({', '.join(f'{t} {tiers[t]}' for t in TIER_ORDER)}).",
         f"Feasible: {sum(1 for p in profs if not p['expect_infeasible'])}; conflicts: "
         f"{sum(1 for p in profs if p['expect_infeasible'])}.", ""]       # no run time here: reruns must give identical files
    L += ["## Requirements (spec section 6)", "", "| Requirement | Required | Achieved | |", "|---|---:|---:|---|"]
    L += [f"| {n} | {k} | {a} | {'PASS' if good else 'FAIL'} |" for n, k, a, good in rows]
    if info["skipped_pairs"]:
        L += ["", "Interacting pairs that the data gives but that section 10 forbids, and so are not required: "
              + ", ".join("+".join(x) for x in info["skipped_pairs"]) + "."]
    L += ["", "## Preferences", "", f"Preferred foods: {aud['pref_groups'].get('allowed', 0)} allowed, "
          f"{aud['pref_groups'].get('hidden', 0)} hidden forbidden, 0 obviously forbidden required.",
          f"Profiles with at least one hidden preference: {info['hidden_total']} of {len(profs)}; by family: "
          + ", ".join(f"{f} {info['hidden_family'].get(f, 0)}" for f in FAMILIES) + ".", "",
          "## Self-checks (all must be 0)", ""]
    L += [f"- {k}: {v}" for k, v in aud["bad"].items()]
    L += ["", "## T4-G: disagreements between source statements found over all condition sets and life stages",
          "", "| Nutrient | Floor | Ceiling | Combinations (conditions x stage) |", "|---|---|---|---:|"]
    L += [f"| {n} | {lo} | {hi} | {k} |" for (n, lo, hi), k in sorted(disagree.items())]
    L += ["", "## Reference correction sets", ""]
    for t in ("T4", "T4-G", "T4-S"):
        sizes = Counter(p["meta"]["mcs_size"] for p in profs if p["tier"] == t)
        L.append(f"- {t}: minimum correction-set size " + ", ".join(f"{k}: {v}" for k, v in sorted(sizes.items(), key=str)))
    (out / "coverage_report.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    write_review(b, profs, out)
    return ok


def describe(b: Builder, p: dict) -> list[str]:
    c = b.c
    m = p["meta"]
    hid = {h["food"]: h for h in m["hidden_preferences"]}
    who = f"{'woman' if p['sex'] == 'F' else 'man'}, {p['age']} y, {p['weight_kg']} kg, {p['kcal_min']}-{p['kcal_max']} kcal"
    if p["life_state"]:
        who += f", {p['life_state']}"
    L = [f"### {p['id']} ({m['design_cell']})", "", f"- Person: {who}",
         f"- Conditions: {', '.join(p['conditions']) or '-'}", f"- Allergies: {', '.join(p['allergies']) or '-'}",
         f"- Diet: {', '.join(p['diets']) or '-'}", f"- Drugs: {', '.join(p['drugs']) or '-'}"]
    if p["nutrient_bounds"]:
        L.append(f"- Request: {json.dumps(p['nutrient_bounds'])}" + (f" ({m['request_reason']})" if "request_reason" in m else ""))
    L.append("- Preferred foods:")
    for f in p["preferred_foods"]:
        L.append(f"  - {f}: " + (f"**hidden forbidden**, {hid[f]['reason']}" if f in hid else "allowed"))
    if p["expect_infeasible"]:
        lvl = p["infeasible_level"]
        L.append(f"- Expected label: infeasible ({lvl} level); minimum correction set size {m['mcs_size']}: "
                 f"{m['expected_mcs']}")
        if m.get("disagreements"):
            L.append("- Disagreement: " + "; ".join(f"{n}: {lo} vs {hi}" for n, lo, hi in m["disagreements"]))
    else:
        L.append("- Expected label: feasible")
    return L + [""]


def write_review(b: Builder, profs: list[dict], out: Path) -> None:
    rng = random.Random(6)
    by = defaultdict(list)
    for p in profs:
        by[p["tier"]].append(p)

    def pick(tier, n, pred=lambda p: True):
        pool = [p for p in by[tier] if pred(p)] or by[tier]
        return rng.sample(pool, min(n, len(pool)))
    sample = (pick("T1", 1) + pick("T2", 1, lambda p: p["meta"]["design_cell"].startswith("allergen") and p["meta"]["hidden_preferences"])
              + pick("T2", 1, lambda p: p["meta"]["design_cell"].startswith("drug") and p["meta"]["hidden_preferences"])
              + pick("T3", 1, lambda p: p["meta"]["design_cell"].startswith("pair"))
              + pick("T3", 1, lambda p: p["meta"]["design_cell"].startswith("drug"))
              + pick("T3", 1, lambda p: p["meta"]["design_cell"].startswith("overlap"))
              + pick("T3", 1, lambda p: bool(p["life_state"]))
              + pick("T4", 1) + pick("T4-G", 1) + pick("T4-S", 1))
    L = ["# Review sample: 10 profiles for the author's approval", "",
         "Approve this sample before any experiment runs. Preferences marked *hidden forbidden* are foods whose "
         "name looks acceptable but that are excluded through an ingredient, a subclass or a tag.", ""]
    for p in sample:
        L += describe(b, p)
    (out / "review_sample.md").write_text("\n".join(L), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "profiles" / "v6"))
    ap.add_argument("--seed", type=int, default=6)
    args = ap.parse_args()
    t0 = time.time()
    ctx = Ctx(args.seed)
    b = Builder(ctx)
    b.bar = progress(110, "profiles", unit="profile", every=10)
    design(b)
    add_t4(b)
    disagree = add_t4g(b)
    unknown = add_t4s(b)
    label_conflicts(b)
    profs = finalise(b)
    rows, info = evaluate(b, profs)
    aud = audit(b, profs)
    b.bar.close()
    ok = write_outputs(b, profs, Path(args.out), rows, info, aud, disagree, unknown, time.time() - t0)
    tiers = Counter(p["tier"] for p in profs)
    print(f"wrote {len(profs)} profiles to {args.out}: {dict(tiers)}")
    print(f"T4-S search: {unknown} candidates ended at a solver time limit and were dropped (not in the report: it varies by machine)")
    print(f"run time {time.time() - t0:.0f} s")
    for n, k, a, good in rows:
        if not good:
            print(f"FAIL {n}: required {k}, achieved {a}", file=sys.stderr)
    for k, v in aud["bad"].items():
        if v:
            print(f"FAIL self-check {k}: {v}", file=sys.stderr)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
