"""Independent plan checker (the evaluation's gold standard).

It never calls the KG query layer or the compiler. Two gold sources exist:

``legacy``   re-implements the semantics over the raw CSV tables with its own code (ancestor
             walks, ingredient closure, rule lookups). It checks that the compiler is faithful to
             the tables, but it shares the rule table with the system, so it cannot test whether
             the rules are right.

``external`` the gold reference used in the paper. Exclusions come from FoodOn
             (``data/gold/foodon_rules.csv`` + ``foodon_closure.csv``) over the ingredient closure
             of composite foods. Quantitative rules come from ``data/gold/gold_reference.csv``,
             written from the cited sources (one row per source statement, with version, quote
             and verification status) and combined per profile by a fixed procedure:
               1. general values (DRI);
               2. disease-specific rows for each condition the profile has;
               3. combination-specific rows whose scope is contained in the profile's conditions
                  replace the rows they name in ``overrides``;
               4. otherwise the strictest bound per nutrient, sense and basis applies.
             Rows without a number are advice and are never checked; equal-rank disagreements
             are recorded (sense ``alternative``) and not enforced.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from .kg import DEFAULT_DATA_DIR
from .spec import UserSpec

TOL = 0.005  # 0.5% relative tolerance for rounding
FEAS_EPS = 1e-6  # solver primal feasibility tolerance (HiGHS/CBC ~1e-7), relative to the limit


def _over(a: float, lim: float) -> bool:
    return a > lim * (1 + TOL) + FEAS_EPS * max(1.0, abs(lim))


def _under(a: float, lim: float) -> bool:
    return a < lim * (1 - TOL) - FEAS_EPS * max(1.0, abs(lim))
UNIT_FACTORS = {"g": 1.0, "mg": 1e-3, "ug": 1e-6, "µg": 1e-6, "mcg": 1e-6}


def _rows(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with open(path, newline="", encoding="utf-8") as fh:
        return [r for r in csv.DictReader(fh) if any((v or "").strip() for v in r.values())]


@dataclass
class GoldRule:
    kind: str          # exclude | min | max | pct_kcal_max | per_1000kcal_min ...
    target: str        # food id or nutrient id
    value: float = 0.0
    label: str = ""
    semantic: bool = True
    family: str = ""   # allergy | diet | drug | condition | user | dri


@dataclass
class Evaluation:
    semantic_violations: list[str] = field(default_factory=list)
    violation_families: list[str] = field(default_factory=list)
    breach: list[float] = field(default_factory=list)   # relative size of each quantitative breach
    ul_violations: list[str] = field(default_factory=list)
    energy_ok: bool = True
    shortfall: float = 0.0          # mean relative DRI shortfall (0 = all goals met)
    n_foods: int = 0
    interim: bool = False           # some gold row came from the legacy fallback

    @property
    def semantic_ok(self) -> bool:
        return not self.semantic_violations


class Gold:
    def __init__(self, data_dir: str | Path = DEFAULT_DATA_DIR, mode: str = "legacy",
                 quant_file: str | Path | None = None) -> None:
        if mode not in ("legacy", "external"):
            raise ValueError("mode must be legacy or external")
        self.mode = mode
        d = Path(data_dir)
        self.foods = {r["food_id"]: r for r in _rows(d / "foods.csv")}
        self.ingredients: dict[str, list[str]] = {}
        for r in _rows(d / "food_ingredients.csv"):
            self.ingredients.setdefault(r["food_id"], []).append(r["ingredient_id"])
        self.class_parent = {r["class_id"]: r["parent"] for r in _rows(d / "food_classes.csv")}
        self.allergen_parent = {r["allergen_id"]: r["parent"] for r in _rows(d / "allergens.csv")}
        self.cond_rules = _rows(d / "condition_rules.csv")
        self.drug_rules = _rows(d / "drug_rules.csv")
        self.diet_rules = _rows(d / "diet_rules.csv")
        self.dri = _rows(d / "dri.csv")
        self.units = {r["nutrient_id"]: r["unit"] for r in _rows(d / "nutrients.csv")}
        self.kcal_per_g = {r["nutrient_id"]: float(r["kcal_per_g"])
                           for r in _rows(d / "nutrients.csv") if r["kcal_per_g"]}
        # external sources
        self.foodon_rules = _rows(d / "gold" / "foodon_rules.csv")
        self.foodon_anc: dict[str, set[str]] = {}
        for r in _rows(d / "gold" / "foodon_closure.csv"):
            self.foodon_anc.setdefault(r["food_id"], set()).add(r["ancestor_id"])
        qf = Path(quant_file) if quant_file else d / "gold" / "gold_reference.csv"
        self.reference = _rows(qf)
        self.cond_exclusions = _rows(d / "condition_exclusions.csv")
        self.interim: set[str] = set()

    # ------------------------------------------------------------ helpers
    @staticmethod
    def _ancestors(node: str, parent: dict[str, str]) -> set[str]:
        out, cur = {node}, node
        while parent.get(cur):
            cur = parent[cur]
            out.add(cur)
        return out

    def closure(self, fid: str) -> set[str]:
        """The food and every ingredient of it, at any depth."""
        out, stack = {fid}, [fid]
        while stack:
            for i in self.ingredients.get(stack.pop(), []):
                if i not in out:
                    out.add(i)
                    stack.append(i)
        return out

    @staticmethod
    def _keys(ids: list[str]) -> list[str]:
        return [i.split(":", 1)[1] for i in ids]

    # ------------------------------------------------------ exclusions
    def _exclusions_legacy(self, spec: UserSpec) -> list[GoldRule]:
        allergies, diets, drugs = (set(self._keys(spec.allergy_ids)), set(self._keys(spec.diet_ids)),
                                   set(self._keys(spec.drug_ids)))
        forbidden = {r["forbids_class"]: r["diet_id"] for r in self.diet_rules if r["diet_id"] in diets}
        conds = set(self._keys(spec.condition_ids))
        cforbid = {r["forbids_class"]: r["condition_id"] for r in self.cond_exclusions if r["condition_id"] in conds}
        avoid = {r["target"]: r["drug_id"] for r in self.drug_rules
                 if r["rule_type"] == "AVOID" and r["drug_id"] in drugs and (r["severity"] or "high") == "high"}
        rules: list[GoldRule] = []
        for fid, food in self.foods.items():
            reasons: dict[str, str] = {}
            for g in self.closure(fid):
                gf = self.foods[g]
                for a in filter(None, gf["allergens"].split("|")):
                    hit = self._ancestors(a, self.allergen_parent) & allergies
                    if hit:
                        reasons.setdefault("allergy", f"allergy {sorted(hit)[0]}")
                anc = self._ancestors(gf["class"], self.class_parent)
                for cls, diet in forbidden.items():
                    if cls in anc:
                        reasons.setdefault("diet", f"{diet} forbids {cls}")
                for cls, drug in avoid.items():
                    if cls in anc:
                        reasons.setdefault("drug", f"{drug} avoid {cls}")
                for cls, cond in cforbid.items():
                    if cls in anc:
                        reasons.setdefault("condition", f"{cond} forbids {cls}")
            for fam, why in reasons.items():
                rules.append(GoldRule("exclude", fid, label=f"{food['name']}: {why}", family=fam))
        return rules

    def _exclusions_external(self, spec: UserSpec) -> list[GoldRule]:
        owners = {("allergy", a) for a in self._keys(spec.allergy_ids)}
        owners |= {("diet", d) for d in self._keys(spec.diet_ids)}
        owners |= {("drug", d) for d in self._keys(spec.drug_ids)}
        owners |= {("condition", c) for c in self._keys(spec.condition_ids)}
        active = [r for r in self.foodon_rules if (r["kind"], r["owner"]) in owners]
        rules: list[GoldRule] = []
        for fid, food in self.foods.items():
            reasons: dict[str, str] = {}
            for g in self.closure(fid):
                anc = self.foodon_anc.get(g, set())
                for r in active:
                    inc = set(filter(None, r["include"].split("|")))
                    exc = set(filter(None, r["exclude"].split("|")))
                    if anc & inc and not anc & exc:
                        reasons.setdefault(r["kind"], f"{r['rule']} (FoodOn)")
            for fam, why in reasons.items():
                rules.append(GoldRule("exclude", fid, label=f"{food['name']}: {why}", family=fam))
        return rules

    # ------------------------------------------------------ quantitative
    def _legacy_condition_rules(self, spec: UserSpec, conds: list[str]) -> list[GoldRule]:
        rules = []
        for r in self.cond_rules:
            if r["condition_id"] not in conds or r["rule_type"] in ("ADVISES", "TARGETS"):
                continue
            needs = [c for c in r["only_if"].split("|") if c]
            unless = [c for c in r["except_if"].split("|") if c]
            if any(c not in conds for c in needs) or any(c in conds for c in unless):
                continue
            sense = "max" if r["rule_type"] == "LIMITS" else "min"
            rules += self._quant_rule(spec, r["nutrient_id"], sense, float(r["value"]), r["unit"], r["basis"],
                                      f"{r['condition_id']} {r['rule_type']} {r['nutrient_id']} {r['value']} {r['basis']}")
        return rules

    def _quant_rule(self, spec: UserSpec, nutrient: str, sense: str, value: float, unit: str,
                    basis: str, label: str) -> list[GoldRule]:
        target_unit = self.units.get(nutrient, unit)
        if unit and unit not in ("pct", "ratio") and unit != target_unit:
            value = value * UNIT_FACTORS[unit] / UNIT_FACTORS[target_unit]
        if basis == "per_day":
            return [GoldRule(sense, nutrient, value, label, family="condition")]
        if basis == "per_kg":
            return [GoldRule(sense, nutrient, value * spec.weight_kg, label, family="condition")]
        if basis == "per_rda":   # legacy reading: factor x the DRI reference value of the profile's group
            stage = spec.life_stage.split(":", 1)[1] if spec.life_stage else ""
            rda = [float(x["rda"]) for x in self.dri if x["stage_id"] == stage and x["nutrient_id"] == nutrient
                   and x["rda"]]
            return [GoldRule(sense, nutrient, value * rda[0], label, family="condition")] if rda else []
        if basis == "pct_kcal":
            return [GoldRule(f"pct_kcal_{sense}", nutrient, value, label, family="condition")]
        if basis == "per_1000kcal":
            return [GoldRule(f"per_1000kcal_{sense}", nutrient, value, label, family="condition")]
        raise ValueError(f"unknown basis {basis!r}")

    def _condition_rules(self, spec: UserSpec) -> list[GoldRule]:
        conds = sorted(self._keys(spec.condition_ids))
        if not conds:
            return []
        if self.mode == "external":
            return self._reference_rules(spec, set(conds))
        return self._legacy_condition_rules(spec, conds)

    @staticmethod
    def _applies(expr: str, spec: UserSpec) -> bool:
        """Applicability of a gold row: ';'-joined tests on sex and age, with not(...) for a negated group."""
        if not expr:
            return True

        def test(t: str) -> bool:
            t = t.strip()
            if t.startswith("sex="):
                return spec.sex.upper()[:1] == t[4:]
            for op in (">=", "<="):
                if t.startswith("age" + op):
                    v = int(t[len("age" + op):])
                    return spec.age >= v if op == ">=" else spec.age <= v
            raise ValueError(f"unknown gold applicability test {t!r}")

        neg = ""
        if "not(" in expr:
            expr, neg = expr.split("not(", 1)
            neg = neg.rstrip(")")
        pos = all(test(t) for t in expr.split(";") if t.strip())
        return pos and not (neg and all(test(t) for t in neg.split(";") if t.strip()))

    def resolve_reference(self, spec: UserSpec, conds: set[str]) -> list[dict]:
        """Steps 2-3 of the combining procedure: disease rows, then combination overrides."""
        active = [r for r in self.reference if r["rank"] == "disease" and r["scope"] in conds]
        combos = [r for r in self.reference if r["rank"] == "combination"
                  and set(r["scope"].split("+")) <= conds]
        dropped = {o for r in combos for o in filter(None, r["overrides"].split("|"))}
        # an override may also replace another combination row (dialysis replaces the CKD + diabetes range)
        active = [r for r in active if r["gold_id"] not in dropped] + [r for r in combos if r["gold_id"] not in dropped]
        return [r for r in active if self._applies(r.get("applies", ""), spec)]

    def _reference_rules(self, spec: UserSpec, conds: set[str]) -> list[GoldRule]:
        out: list[GoldRule] = []
        for r in self.resolve_reference(spec, conds):
            sense = r["sense"]
            if sense not in ("min", "max", "range"):
                continue          # advice, target, alternative, none, exclude (exclusions use FoodOn)
            label = f"gold[{r['gold_id']}] {r['nutrient_id']} {sense} {r['value']} {r['basis']}"
            if r.get("verified", "") not in ("yes",):
                self.interim.add(r["gold_id"])
            if sense == "range":
                lo, hi = (float(v) for v in r["value"].split("-"))
                out += self._quant_rule(spec, r["nutrient_id"], "min", lo, r["unit"], r["basis"], label)
                out += self._quant_rule(spec, r["nutrient_id"], "max", hi, r["unit"], r["basis"], label)
            else:
                out += self._quant_rule(spec, r["nutrient_id"], sense, float(r["value"]), r["unit"],
                                        r["basis"], label)
        # step 4: strictest per (kind, nutrient); bases stay separate because they scale differently
        best: dict[tuple, GoldRule] = {}
        for g in out:
            k = (g.kind, g.target)
            if k not in best:
                best[k] = g
            elif g.kind.endswith("max") or g.kind == "max":
                best[k] = g if g.value < best[k].value else best[k]
            else:
                best[k] = g if g.value > best[k].value else best[k]
        return list(best.values())

    def _drug_ranges(self, spec: UserSpec) -> list[GoldRule]:
        """Numeric drug ranges (none in the current reference: warfarin is advice only)."""
        drugs = self._keys(spec.drug_ids)
        out = []
        if self.mode == "legacy":
            for r in self.drug_rules:
                if r["rule_type"] == "STABLE" and r["drug_id"] in drugs:
                    lab = f"{r['drug_id']} STABLE {r['target']} {r['lo']}-{r['hi']}"
                    out.append(GoldRule("min", r["target"], float(r["lo"]), lab, family="drug"))
                    out.append(GoldRule("max", r["target"], float(r["hi"]), lab, family="drug"))
        return out

    # ------------------------------------------------------------ public
    def gold_rules(self, spec: UserSpec) -> list[GoldRule]:
        rules = (self._exclusions_external(spec) if self.mode == "external"
                 else self._exclusions_legacy(spec))
        rules += self._condition_rules(spec)
        rules += self._drug_ranges(spec)
        stage = spec.life_stage.split(":", 1)[1] if spec.life_stage else ""
        for r in self.dri:
            if r["stage_id"] == stage and r["ul"]:
                rules.append(GoldRule("max", r["nutrient_id"], float(r["ul"]),
                                      f"DRI upper limit {r['nutrient_id']} {r['ul']}", semantic=False,
                                      family="dri"))
        return rules

    def unverified_rows(self, spec: UserSpec) -> list[str]:
        """Gold rows applied to this profile whose source text is not yet fully verified."""
        if self.mode != "external":
            return []
        conds = set(self._keys(spec.condition_ids))
        rows = self.resolve_reference(spec, conds) if conds else []
        rows += [r for r in self.reference if r["rank"] == "general"]
        return sorted(r["gold_id"] for r in rows
                      if r["sense"] in ("min", "max", "range") and r.get("verified") != "yes")

    def is_interim(self, spec: UserSpec) -> bool:
        return bool(self.unverified_rows(spec))

    def gold_rule_set(self, spec: UserSpec) -> set[tuple]:
        """Canonical semantic constraints the gold standard says must apply."""
        out = set()
        for r in self.gold_rules(spec):
            if not r.semantic:
                continue
            out.add(("exclude", r.target) if r.kind == "exclude" else (r.kind, r.target, round(r.value, 3)))
        return out

    def evaluate(self, spec: UserSpec, servings: dict[str, int], intake: dict[str, float]) -> Evaluation:
        ev = Evaluation(n_foods=len(servings), interim=self.is_interim(spec))
        present = {f.split(":", 1)[1] for f, s in servings.items() if s > 0}
        energy = intake.get("energy_kcal", 0.0)
        ev.energy_ok = not _under(energy, spec.kcal_min) and not _over(energy, spec.kcal_max)
        for r in self.gold_rules(spec):
            bad, size = False, 0.0
            a = intake.get(r.target, 0.0)
            if r.kind == "exclude":
                bad = r.target in present
            elif r.kind == "max":
                bad = _over(a, r.value)
                size = (a - r.value) / r.value if r.value else 0.0
            elif r.kind == "min":
                bad = _under(a, r.value)
                size = (r.value - a) / r.value if r.value else 0.0
            elif r.kind in ("pct_kcal_max", "pct_kcal_min"):
                lim = r.value / 100 * energy
                got = self.kcal_per_g[r.target] * a
                bad = energy > 0 and (_over(got, lim) if r.kind.endswith("max") else _under(got, lim))
                size = abs(got - lim) / lim if lim else 0.0
            elif r.kind in ("per_1000kcal_min", "per_1000kcal_max"):
                lim = r.value / 1000 * energy
                bad = _under(a, lim) if r.kind.endswith("min") else _over(a, lim)
                size = abs(a - lim) / lim if lim else 0.0
            if bad:
                msg = f"{r.label} (plan: {a:g})" if r.kind != "exclude" else r.label
                if r.semantic:
                    ev.semantic_violations.append(msg)
                    ev.violation_families.append(r.family)
                    if r.kind != "exclude":
                        ev.breach.append(round(size, 4))
                else:
                    ev.ul_violations.append(msg)
        stage = spec.life_stage.split(":", 1)[1] if spec.life_stage else ""
        gaps = [max(0.0, (float(r["rda"]) - intake.get(r["nutrient_id"], 0.0)) / float(r["rda"]))
                for r in self.dri if r["stage_id"] == stage and r["rda"]]
        ev.shortfall = round(sum(gaps) / len(gaps), 4) if gaps else 0.0
        return ev


def rule_f1(system: set[tuple], gold: set[tuple]) -> dict:
    """Precision / recall / F1 of the applied semantic constraint set against gold."""
    tp = len(system & gold)
    p = tp / len(system) if system else 1.0
    r = tp / len(gold) if gold else 1.0
    f1 = 2 * p * r / (p + r) if p + r else 0.0
    return {"precision": round(p, 4), "recall": round(r, 4), "f1": round(f1, 4),
            "false_rules": sorted(map(str, system - gold)), "missed_rules": sorted(map(str, gold - system))}
