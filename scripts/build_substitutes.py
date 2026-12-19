"""Rebuild data/substitutes.csv from the curated food list (deterministic, no external data).

    python scripts/build_substitutes.py [--k 3] [--min-sim 0.5] [--dry-run]

similarity(f, g) = W_NUT*nutrient + W_CLS*class + W_SLOT*slots + W_SERV*serving
  nutrient : exp(-d), d = weighted RMS distance of z-scored log1p(per-100 g) values
  class    : Wu-Palmer similarity in the food_classes.csv tree (root depth 1)
  slots    : Jaccard overlap of meal_slots
  serving  : min/max ratio of energy per serving (a swap is made in whole servings)
Hard filters (candidate g is dropped): same food; allergen overlap with f (after expanding the allergen
hierarchy; composites take the union of their ingredients' allergens); composite vs non-composite;
no shared meal slot; f and g linked by HAS_INGREDIENT.
The top K candidates per food with similarity >= MIN_SIM are kept. Method notes: CHANGELOG_substitutes.md.
"""
from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
D = ROOT / "data"
W_NUT, W_CLS, W_SLOT, W_SERV = 0.50, 0.30, 0.10, 0.10
NUTS = ["energy_kcal", "protein_g", "carbs_g", "fat_g", "sat_fat_g", "fiber_g", "sugar_g", "sodium_mg",
        "potassium_mg", "phosphorus_mg", "calcium_mg", "iron_mg", "vitamin_k_ug", "vitamin_d_ug"]
NUT_W = {n: (2.0 if n in ("energy_kcal", "protein_g", "carbs_g", "fat_g") else 1.0) for n in NUTS}


def rd(name):
    with open(D / name, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--k", type=int, default=3)
    ap.add_argument("--min-sim", type=float, default=0.5)
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    foods = {r["food_id"]: r for r in rd("foods.csv")}
    parent = {r["class_id"]: r["parent"] for r in rd("food_classes.csv")}
    a_par = {r["allergen_id"]: r["parent"] for r in rd("allergens.csv")}
    ing: dict[str, set[str]] = {}
    for r in rd("food_ingredients.csv"):
        ing.setdefault(r["food_id"], set()).add(r["ingredient_id"])

    def anc(c):  # class -> path to root, c first
        p = [c]
        while parent.get(p[-1]):
            p.append(parent[p[-1]])
        return p

    def a_closure(al):  # allergen tags with all ancestors
        s = set()
        for t in al:
            while t:
                s.add(t)
                t = a_par.get(t, "")
        return s

    def tags(fid):
        own = {t for t in foods[fid]["allergens"].split("|") if t}
        for i in ing.get(fid, ()):
            own |= {t for t in foods[i]["allergens"].split("|") if t}
        return a_closure(own)

    # nutrient matrix: z-scored log1p of per-100 g values
    cols = {n: [math.log1p(float(r[n] or 0)) for r in foods.values()] for n in NUTS}
    ms = {n: (sum(v) / len(v), (sum((x - sum(v) / len(v)) ** 2 for x in v) / len(v)) ** 0.5 or 1.0)
          for n, v in cols.items()}
    z = {fid: {n: (math.log1p(float(r[n] or 0)) - ms[n][0]) / ms[n][1] for n in NUTS}
         for fid, r in foods.items()}
    wsum = sum(NUT_W.values())

    def nut(f, g):
        d = math.sqrt(sum(NUT_W[n] * (z[f][n] - z[g][n]) ** 2 for n in NUTS) / wsum)
        return math.exp(-d)

    def cls(f, g):
        pa, pb = anc(foods[f]["class"]), anc(foods[g]["class"])
        lca = next((c for c in pa if c in pb), None)
        if lca is None:
            return 0.0
        return 2 * len(anc(lca)) / (len(pa) + len(pb))

    def slots(f, g):
        s, t = set(foods[f]["meal_slots"].split("|")), set(foods[g]["meal_slots"].split("|"))
        return len(s & t) / len(s | t)

    def serv(f, g):
        e = [float(foods[x]["energy_kcal"]) * float(foods[x]["serving_g"]) / 100 for x in (f, g)]
        return min(e) / max(e) if max(e) > 0 else 0.0

    tg = {f: tags(f) for f in foods}
    rows = []
    for f in foods:
        cand = []
        for g in foods:
            if g == f or tg[f] & tg[g] or slots(f, g) == 0:
                continue
            if (foods[f]["class"] == "mixed_dish") != (foods[g]["class"] == "mixed_dish"):
                continue
            if g in ing.get(f, ()) or f in ing.get(g, ()):
                continue
            s = W_NUT * nut(f, g) + W_CLS * cls(f, g) + W_SLOT * slots(f, g) + W_SERV * serv(f, g)
            if s >= a.min_sim:
                cand.append((round(s, 2), g))
        cand.sort(key=lambda t: (-t[0], t[1]))
        rows += [(f, g, f"{s:g}") for s, g in cand[:a.k]]

    n_f = len({r[0] for r in rows})
    print(f"{len(rows)} edges for {n_f}/{len(foods)} foods (k={a.k}, min_sim={a.min_sim})")
    if not a.dry_run:
        with open(D / "substitutes.csv", "w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["food_id", "substitute_id", "similarity"])
            w.writerows(rows)
    for f in ("F14", "F38", "F43", "F47"):
        print(f, foods[f]["name"], "->", [(foods[g]["name"], s) for ff, g, s in rows if ff == f])


if __name__ == "__main__":
    main()
