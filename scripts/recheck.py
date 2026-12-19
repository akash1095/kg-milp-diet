"""Independent re-check of the headline numbers from results/*/runs.csv.

Shares no code with kgdiet (no import of verify, compiler or the KG). Nutrient totals come straight
from data/foods.csv; exclusions from the FoodOn closure and rule files in data/gold/ over the
ingredient lists; quantitative limits are hand-coded here from the gold reference
(data/gold/gold_reference.csv as written on 10 Dec 2026, combining procedure applied by hand).
For every planned rule-feasible profile it recomputes whether the plan breaks a gold rule and
compares the verdict with ``svr_ext`` in runs.csv.

Usage: python scripts/recheck.py [results/ladder/runs.csv results/solvers/runs.csv ...]
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data"
TOL, EPS = 0.005, 1e-6


def rows(p):
    with open(p, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


foods = {r["food_id"]: r for r in rows(D / "foods.csv")}
ingr: dict[str, list[str]] = {}
for r in rows(D / "food_ingredients.csv"):
    ingr.setdefault(r["food_id"], []).append(r["ingredient_id"])
anc: dict[str, set[str]] = {}
for r in rows(D / "gold" / "foodon_closure.csv"):
    anc.setdefault(r["food_id"], set()).add(r["ancestor_id"])
frules = rows(D / "gold" / "foodon_rules.csv")
ALLERGY = {"tree nuts": "tree_nut", "peanut": "peanut", "milk": "milk", "egg": "egg", "fish": "fish"}
COND = {"ckd": "ckd3"}


def closure(f):
    out, todo = set(), [f]
    while todo:
        x = todo.pop()
        if x not in out:
            out.add(x)
            todo += ingr.get(x, [])
    return out


def forbidden(f, owners):
    for x in closure(f):
        a = anc.get(x, set())
        for r in frules:
            if (r["kind"], r["owner"]) in owners:
                inc = set(filter(None, r["include"].split("|")))
                exc = set(filter(None, r["exclude"].split("|")))
                if a & inc and not a & exc:
                    return True
    return False


def limits(p):
    """Gold reference, combined by hand: (nutrient, sense, value per day) or (nutrient, kind, rate)."""
    c = {COND.get(x, x) for x in p.get("conditions", [])}
    w, sex, age = p["weight_kg"], p["sex"], p["age"]
    out = []
    if c & {"t2dm", "hypertension", "ckd3"}:
        out.append(("sodium_mg", "max", 2300))                    # ADA / AHA-ACC / KDOQI
    if "t2dm" in c:
        out.append(("fiber_per_1000kcal", "min", 14))             # ADA section 5
    if "hypertension" in c and "ckd3" not in c:
        out.append(("potassium_mg", "min", 3500))                 # removed with CKD (combination row)
    if "ckd3" in c and "dialysis" in c:                           # v5: dialysis replaces the CKD rows
        out += [("protein_g", "min", 1.0 * w), ("protein_g", "max", 1.2 * w)]      # KDOQI, CKD 5D
    elif "ckd3" in c and "t2dm" in c:
        out += [("protein_g", "min", 0.6 * w), ("protein_g", "max", 0.8 * w)]      # KDOQI 3.0.2
    elif "ckd3" in c:
        out += [("protein_g", "min", 0.55 * w), ("protein_g", "max", 0.60 * w)]    # KDOQI 3.0.1
    if "ckd3" in c and "dialysis" not in c:
        out += [("calcium_mg", "min", 800), ("calcium_mg", "max", 1000)]            # KDOQI 6.2.1 (v5)
    if "dyslipidaemia" in c:
        out.append(("satfat_pct_kcal", "max", 6))                 # AHA/ACC 2013
    if "osteoporosis" in c:
        if (sex == "F" and age >= 51) or (sex == "M" and age >= 71):
            out.append(("calcium_mg", "min", 1200))
        else:
            out.append(("calcium_mg", "min", 1000))
    return out


def check(p, serv):
    owners = {("allergy", ALLERGY.get(a, a)) for a in p.get("allergies", [])} | {("diet", d) for d in p.get("diets", [])} \
        | {("drug", d) for d in p.get("drugs", [])} | {("condition", COND.get(x, x)) for x in p.get("conditions", [])}
    tot: dict[str, float] = {}
    for f, s in serv.items():
        g = float(foods[f]["serving_g"]) * s
        for k in ("energy_kcal", "protein_g", "fiber_g", "sodium_mg", "potassium_mg", "sat_fat_g", "calcium_mg"):
            tot[k] = tot.get(k, 0.0) + float(foods[f][k] or 0) * g / 100
    bad = [f for f in serv if forbidden(f, owners)]
    for n, sense, v in limits(p):
        if n == "fiber_per_1000kcal":
            got, v = tot.get("fiber_g", 0), v / 1000 * tot.get("energy_kcal", 0)
        elif n == "satfat_pct_kcal":
            got, v = 9 * tot.get("sat_fat_g", 0), v / 100 * tot.get("energy_kcal", 0)
        else:
            got = tot.get(n, 0)
        eps = EPS * max(1.0, v)
        if (sense == "max" and got > v * (1 + TOL) + eps) or (sense == "min" and got < v * (1 - TOL) - eps):
            bad.append(f"{n} {sense} {v:.1f} (got {got:.2f})")
    return bad


def main():
    profs = {}
    for f in (ROOT / "profiles" / "v5").glob("seed*/*.json"):
        p = json.loads(f.read_text())
        profs[(str(p["meta"]["seed"]), p["id"])] = p
    files = sys.argv[1:] or [str(ROOT / "results" / "ladder" / "runs.csv"), str(ROOT / "results" / "solvers" / "runs.csv")]
    total_agree = total = 0
    lines = []
    for path in files:
        if not Path(path).exists():
            continue
        runs = rows(path)
        groups = sorted({(r["system"], r.get("solver", "")) for r in runs})
        for system, solver in groups:
            rs = [r for r in runs if r["system"] == system and r.get("solver", "") == solver
                  and r["expect_infeasible"] == "False" and r["planned"] == "True"]
            if not rs:
                continue
            agree = mine = 0
            dis = []
            for r in rs:
                p = profs[(r["seed"], r["profile"])]
                v = check(p, json.loads(r["servings"]))
                mine += bool(v)
                if bool(v) == (r["svr_ext"] == "1"):
                    agree += 1
                else:
                    dis.append((r["profile"], v[:3], r["details_ext"][:200]))
            total_agree += agree
            total += len(rs)
            lines.append(f"{Path(path).parent.name:9s} {system:16s} {solver:6s} independent {mine:4d}/{len(rs):4d} "
                         f"= {mine / len(rs):6.1%}; runs.csv {sum(r['svr_ext'] == '1' for r in rs):4d}; "
                         f"agreement {agree}/{len(rs)}")
            for d in dis[:3]:
                lines.append(f"    disagree: {d}")
    lines.append(f"TOTAL per-plan agreement: {total_agree}/{total}")
    print("\n".join(lines))
    out = ROOT / "results" / "recheck.txt"
    out.parent.mkdir(exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
