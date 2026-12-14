"""Add mixed dishes (composites with ingredient lists) and the staple foods they need to data/.

Run once (aborts if C20 already exists):

    python scripts/add_mixed_dishes.py

Why: the first 300-food merge (scripts/merge_staged_foods.py) only added single-ingredient foods, so
the planner could not serve a meal such as soup, pasta with sauce, a sandwich or a taco. This script adds
  * 10 staple single foods (G224-G233) that existing dishes need and the KG lacked: shrimp, tahini, sesame
    seeds, soy sauce, white bread, flour tortilla, hamburger roll, ground beef, tomato sauce, chicken thigh;
  * 41 mixed dishes (C20-C60) with nutrients from one USDA SR Legacy record each;
  * the ingredient links (data/food_ingredients.csv, HAS_INGREDIENT) for every new dish;
  * one new ingredient row for the existing hummus (C03): tahini, so a sesame allergy now excludes it.

Mixed dishes carry NO allergen tags of their own. Their allergens come only from their ingredients (the
mechanism the hierarchy ablation tests), so every ingredient list must name every allergen-bearing
ingredient of the dish; mayonnaise-type dressings are written as egg + oil because the KG mayonnaise
(G135) has no egg tag. Staples are mapped to FoodOn by label match as in merge_staged_foods.py; mixed
dishes have no FoodOn class (the external gold derives them from their ingredients).

Everything added here is status=to-verify: the ingredient lists were written from the SR Legacy
description and a typical recipe, with water, salt, spices and trace ingredients omitted.
"""
from __future__ import annotations

import csv
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from merge_staged_foods import ALIASES, OBO, SUFFIXES, candidates, rows, write  # noqa: E402
from propose_foods import NBR, SR, VITD_IU_NBR, new_tags  # noqa: E402

# id, name, fdc_id, serving_g, max_servings, class, meal_slots
STAPLES = [
    ("G224", "Shrimp (cooked, moist heat)", "171971", 85, 2, "fish_seafood", "L|D"),
    ("G225", "Tahini (sesame butter, roasted)", "170189", 15, 2, "seed", "L|S"),
    ("G226", "Sesame seeds (whole, dried)", "170150", 9, 2, "seed", "B|L|D|S"),
    ("G227", "Soy sauce (soy and wheat, shoyu)", "174277", 15, 2, "legume", "L|D"),
    ("G228", "White bread (commercially prepared)", "174924", 30, 4, "wheat_product", "B|L"),
    ("G229", "Flour tortilla", "167535", 45, 3, "wheat_product", "B|L|D"),
    ("G230", "Hamburger roll", "167923", 50, 2, "wheat_product", "L|D"),
    ("G231", "Ground beef 85% lean (crumbles, cooked)", "174034", 85, 2, "red_meat", "L|D"),
    ("G232", "Tomato sauce (canned)", "170054", 120, 2, "other_vegetable", "L|D"),
    ("G233", "Chicken thigh (roasted, meat only)", "172388", 85, 2, "poultry", "L|D"),
]
# tags a person would put on the staple; new_tags adds wheat/soy/sesame/shellfish from the name
STAPLE_BASE_TAGS = {"G224": ["shellfish"], "G228": ["wheat"], "G229": ["wheat"], "G230": ["wheat"]}

# id, name, fdc_id, serving_g, max_servings, meal_slots, ingredient food ids
DISHES = [
    ("C20", "Spaghetti with meat sauce (frozen entree)", "172089", 250, 1, "L|D", ["G214", "G231", "G232", "F25"]),
    ("C21", "Spaghetti with tomato sauce (no meat)", "169033", 250, 1, "L|D", ["G214", "G232", "F26", "F25", "F50", "F42"]),
    ("C22", "Chicken noodle soup (canned)", "174548", 245, 2, "L|D", ["F44", "G214", "F22", "F25"]),
    ("C23", "Tomato soup (condensed, prepared)", "174547", 245, 2, "L|D", ["G232", "F38", "F54", "G222"]),
    ("C24", "Split pea soup (canned)", "174534", 245, 2, "L|D", ["F30", "F22", "F25"]),
    ("C25", "Lentil soup (French lentil)", "171577", 245, 2, "L|D", ["F07", "F22", "F25", "F26", "F50"]),
    ("C26", "Chili con carne with beans (canned)", "172097", 250, 1, "L|D", ["G231", "G099", "G232", "F25"]),
    ("C27", "Beef stew (canned)", "173330", 245, 1, "L|D", ["F46", "F23", "F22", "F25"]),
    ("C28", "Chicken pot pie (frozen)", "173331", 230, 1, "L|D", ["F44", "F23", "F22", "F30", "G222", "F54", "F38"]),
    ("C29", "Fried rice (no meat)", "167668", 200, 1, "L|D", ["F02", "F43", "F30", "F22", "F25", "G227", "F50"]),
    ("C30", "Shrimp and vegetables (Chinese)", "168080", 250, 1, "L|D", ["G224", "F21", "F22", "F31", "G227", "F50"]),
    ("C31", "Chicken chow mein", "168083", 250, 1, "L|D", ["F44", "G212", "F25", "G227"]),
    ("C32", "Vegetable lo mein (no meat)", "167677", 250, 1, "L|D", ["G214", "F21", "F22", "F31", "G227", "F50"]),
    ("C33", "Soft taco with ground beef, cheese and lettuce", "167658", 130, 2, "L|D", ["G229", "G231", "F40", "G090"]),
    ("C34", "Cheese quesadilla", "169035", 150, 1, "L|D", ["G229", "F40"]),
    ("C35", "Chicken quesadilla", "170765", 160, 1, "L|D", ["G229", "F40", "F44"]),
    ("C36", "Cheese enchilada", "169855", 170, 1, "L|D", ["G229", "F40", "G232"]),
    ("C37", "Cheeseburger (single patty, plain)", "170294", 120, 1, "L|D", ["G230", "G231", "F40"]),
    ("C38", "Fish sandwich with tartar sauce", "170296", 140, 1, "L|D", ["G230", "F49", "F43", "F50"]),
    ("C39", "Chicken tenders (breaded)", "173321", 100, 1, "L|D", ["F44", "G222", "F43"]),
    ("C40", "Chicken fillet sandwich", "170295", 180, 1, "L|D", ["G230", "F44", "G222"]),
    ("C41", "Falafel (home prepared)", "172455", 60, 2, "L|D|S", ["F08", "F25", "F50"]),
    ("C42", "Potato salad with egg", "173343", 140, 1, "L|D", ["F23", "F43", "F50", "F25"]),
    ("C43", "Pancakes (from dry mix, prepared)", "175006", 80, 2, "B", ["G222", "F38", "F43"]),
    ("C44", "French toast (made with 2% milk)", "174998", 65, 2, "B", ["G228", "F43", "F38"]),
    ("C45", "Yogurt parfait with fruit and granola", "170355", 150, 1, "B|S", ["F39", "F36", "F03", "F14"]),
    ("C46", "Cheese sauce (from recipe)", "172200", 60, 1, "L|D", ["F54", "G222", "F38", "F40"]),
    ("C47", "Peanut sauce (peanut butter and soy sauce)", "174070", 30, 1, "L|D", ["F12", "G227"]),
    ("C48", "Waffle (buttermilk, frozen)", "167516", 35, 2, "B", ["G222", "F43", "F38"]),
    ("C49", "Sausage, egg and cheese breakfast biscuit", "169781", 150, 1, "B", ["G178", "F43", "F40", "G222", "F54"]),
    ("C50", "Garden vegetable soup (canned)", "172900", 245, 2, "L|D", ["F22", "F26", "F30", "F25"]),
    ("C51", "Mashed potatoes (whole milk and butter)", "168555", 210, 2, "L|D", ["F23", "F38", "F54"]),
    ("C52", "Baked beans (home prepared)", "173731", 254, 1, "L|D", ["G099", "F25", "G232"]),
    ("C53", "Coleslaw", "169026", 120, 1, "L|D", ["G080", "F22", "F43", "F50"]),
    ("C54", "Tuna submarine sandwich (white bread)", "170299", 200, 1, "L|D", ["G228", "F48", "F43", "F50", "G090", "F26"]),
    ("C55", "Roast beef submarine sandwich (white bread)", "170298", 200, 1, "L|D", ["G228", "F46", "G090", "F26"]),
    ("C56", "Scrambled eggs", "173272", 100, 2, "B", ["F43", "F54"]),
    ("C57", "Egg roll (vegetable)", "172105", 90, 2, "L|D|S", ["G222", "G080", "F22", "F25", "F50", "G227"]),
    ("C58", "Salisbury steak with gravy (frozen)", "168965", 200, 1, "L|D", ["F46", "G222", "F25", "F54"]),
    ("C59", "Spanish rice", "167665", 150, 1, "L|D", ["F02", "G232", "F25", "F28"]),
    ("C60", "Burrito with beans, cheese and beef", "173278", 190, 1, "L|D", ["G229", "G099", "G231", "F40"]),
]
EXTRA_INGREDIENTS = [("C03", "G225")]   # hummus contains tahini
LOCAL_ALIASES = [(r"hamburger rolls", "FOODON_03301931"),     # "wheat roll or bun"; no label match for the SR name
                 (r"^tomato products, canned, sauce$", "FOODON_03301217")]   # "tomato sauce"


def main() -> None:
    foods = rows(DATA / "foods.csv")
    if any(f["food_id"] == "C20" for f in foods):
        raise SystemExit("C20 already in foods.csv: this script was probably run already")
    fields = list(foods[0].keys())
    nut_cols = fields[fields.index("meal_slots") + 1:]
    known = {f["food_id"] for f in foods} | {s[0] for s in STAPLES}
    for d in DISHES:
        for i in d[6]:
            assert i in known, f"{d[0]}: unknown ingredient {i}"

    # --- USDA values
    with open(SR / "nutrient.csv", newline="", encoding="utf-8") as fh:
        nbr_to_id = {r["nutrient_nbr"].strip(): r["id"] for r in csv.DictReader(fh) if r.get("nutrient_nbr")}
    id_to_col = {nbr_to_id[n]: c for c, n in NBR.items() if n in nbr_to_id}
    wanted = {s[2] for s in STAPLES} | {d[2] for d in DISHES}
    vals: dict[str, dict[str, float]] = {}
    iu: dict[str, float] = {}
    with open(SR / "food_nutrient.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["fdc_id"] in wanted:
                if r["nutrient_id"] in id_to_col:
                    vals.setdefault(r["fdc_id"], {})[id_to_col[r["nutrient_id"]]] = float(r["amount"])
                elif r["nutrient_id"] == nbr_to_id.get(VITD_IU_NBR):
                    iu[r["fdc_id"]] = float(r["amount"])
    from_iu = set()
    for f, v in iu.items():
        if "vitamin_d_ug" not in vals.get(f, {}):
            vals.setdefault(f, {})["vitamin_d_ug"] = v / 40.0
            from_iu.add(f)
    with open(SR / "food.csv", newline="", encoding="utf-8") as fh:
        sr_desc = {r["fdc_id"]: r["description"] for r in csv.DictReader(fh) if r["fdc_id"] in wanted}
    assert wanted <= set(sr_desc), f"fdc ids not in SR Legacy: {wanted - set(sr_desc)}"

    # --- rows; prices: staples = median of their class, dishes = mean of their ingredients (derived)
    price = {f["food_id"]: float(f["price_per_100g"]) for f in foods if f["price_per_100g"]}
    cls_of = {f["food_id"]: f["class"] for f in foods}
    prov = rows(DATA / "nutrient_provenance.csv")
    review, new_rows = [], []

    def make_row(fid, name, fdc, sg, ms, cls, slots, tags, pr, price_src):
        r = {k: "" for k in fields}
        r.update({"food_id": fid, "name": name, "fdc_id": fdc, "serving_g": sg, "max_servings": ms,
                  "price_per_100g": f"{pr:.2f}", "class": cls, "allergens": "|".join(tags), "meal_slots": slots})
        flags = []
        for c in nut_cols:
            if c in vals.get(fdc, {}):
                r[c] = f"{vals[fdc][c]:g}"
                src = "USDA FDC SR Legacy 2018-04" + (" (vitamin D from IU / 40)"
                                                      if c == "vitamin_d_ug" and fdc in from_iu else "")
            else:
                r[c] = "0"
                src = "imputed as 0 (not reported in SR Legacy)"
                flags.append(f"{c} imputed 0")
            prov.append({"food_id": fid, "nutrient_id": c, "fdc_id": fdc, "source": src})
        review.append({"food_id": fid, "batch": "v5.2-mixed", "status": "to-verify", "price_source": price_src,
                       "flags": "; ".join(flags), "sr_description": sr_desc[fdc]})
        new_rows.append(r)
        price[fid], cls_of[fid] = pr, cls

    for fid, name, fdc, sg, ms, cls, slots in STAPLES:
        same = sorted(price[i] for i, c in cls_of.items() if c == cls and i in price)
        pr = same[len(same) // 2] if same else statistics.median(price.values())
        tags = list(dict.fromkeys(STAPLE_BASE_TAGS.get(fid, []) + new_tags(name, cls)))
        make_row(fid, name, fdc, sg, ms, cls, slots, tags, pr, f"derived: median of class {cls}")
    for fid, name, fdc, sg, ms, slots, ing in DISHES:
        make_row(fid, name, fdc, sg, ms, "mixed_dish", slots, [], sum(price[i] for i in ing) / len(ing),
                 "derived: mean of ingredient prices")

    # --- FoodOn: label match for the staples (same procedure as merge_staged_foods.py), none for dishes
    import rdflib
    from rdflib.namespace import RDFS
    g = rdflib.Graph()
    g.parse(DATA / "foodkg" / "foodon_2018-11-01.owl")
    label, by_label, parents = {}, {}, {}
    for sub, o in g.subject_objects(RDFS.label):
        if str(sub).startswith(OBO + "FOODON_"):
            i = str(sub)[len(OBO):]
            label[i] = str(o)
            by_label.setdefault(str(o).lower(), []).append(i)
    for sub, o in g.subject_objects(RDFS.subClassOf):
        if isinstance(o, rdflib.URIRef):
            parents.setdefault(str(sub), set()).add(str(o))

    def ancestors(i):
        start = OBO + i
        seen, stack = {start}, [start]
        while stack:
            for p in parents.get(stack.pop(), ()):
                if p not in seen:
                    seen.add(p)
                    stack.append(p)
        return {a[len(OBO):] for a in seen if a.startswith(OBO)}

    fmap = rows(DATA / "foodon_map.csv")
    closure = rows(DATA / "gold" / "foodon_closure.csv")
    map_note = {}
    for fid, name, fdc, *_ in STAPLES:
        pick, note = None, ""
        for rx, fo in list(ALIASES) + LOCAL_ALIASES:
            if re.search(rx, sr_desc[fdc], re.I):
                pick, note = fo, f"auto: alias {rx}"
        for c in ([] if pick else candidates(sr_desc[fdc])):
            for suf in SUFFIXES:
                ids = sorted(by_label.get(c + suf, []), key=lambda x: (not x.startswith("FOODON_000"), x))
                if ids:
                    pick, note = ids[0], f"auto: label match '{c + suf}'"
                    break
            if pick:
                break
        if not pick:
            raise SystemExit(f"{fid} {name}: no FoodOn class found (add an alias)")
        fmap.append({"food_id": fid, "foodon_id": pick, "foodon_label": label.get(pick, ""), "note": note})
        map_note[fid] = f"{note} -> {label.get(pick, '')}"
        for a in sorted(ancestors(pick)):
            closure.append({"food_id": fid, "foodon_id": pick, "ancestor_id": a, "ancestor_label": label.get(a, "")})
    for d in DISHES:
        fmap.append({"food_id": d[0], "foodon_id": "", "foodon_label": "",
                     "note": "composite: gold status follows its ingredients"})
        map_note[d[0]] = "composite (no FoodOn class)"

    # --- ingredient links
    links = rows(DATA / "food_ingredients.csv")
    src = "SR Legacy description and typical recipe (mapped to KG foods)"
    for d in DISHES:
        links += [{"food_id": d[0], "ingredient_id": i, "source": src, "status": "to-verify"} for i in d[6]]
    links += [{"food_id": a, "ingredient_id": b, "source": "tahini added to hummus (v5.2)",
               "status": "to-verify"} for a, b in EXTRA_INGREDIENTS]

    # --- write
    write(DATA / "foods.csv", fields, foods + new_rows)
    write(DATA / "nutrient_provenance.csv", ["food_id", "nutrient_id", "fdc_id", "source"], prov)
    write(DATA / "foodon_map.csv", ["food_id", "foodon_id", "foodon_label", "note"], fmap)
    write(DATA / "gold" / "foodon_closure.csv", ["food_id", "foodon_id", "ancestor_id", "ancestor_label"], closure)
    write(DATA / "food_ingredients.csv", ["food_id", "ingredient_id", "source", "status"], links)
    for r in review:
        r["foodon_source"] = map_note[r["food_id"]]
    write(DATA / "foods_review.csv", ["food_id", "batch", "status", "price_source", "foodon_source", "flags",
                                      "sr_description"], rows(DATA / "foods_review.csv") + review)
    print(f"foods.csv: {len(foods)} + {len(new_rows)} = {len(foods) + len(new_rows)}"
          f" ({len(STAPLES)} staples, {len(DISHES)} mixed dishes); ingredient links: {len(links)}")
    for s in STAPLES:
        r = next(x for x in new_rows if x["food_id"] == s[0])
        print(f"  {s[0]} {s[1]:42s} tags={r['allergens'] or '-':22s} {map_note[s[0]]}")


if __name__ == "__main__":
    main()
