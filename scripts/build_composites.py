"""Add composite foods, their ingredient links and the FoodOn mapping to data/.

Run once (idempotent: rows that already exist are replaced):

    python scripts/build_composites.py --fdc-dir data/FoodData_Central_sr_legacy_food_csv_2018-04/FoodData_Central_sr_legacy_food_csv_2018-04

What it writes
  data/foods.csv              + 5 ingredient foods (F51-F55) and 16 composite foods (C01-C16);
                                nutrient values from USDA FDC SR Legacy 2018-04 by fdc_id
  data/food_ingredients.csv   composite -> ingredient links (HAS_INGREDIENT)
  data/food_classes.csv       + class mixed_dish
  data/allergens.csv          + pine_nut (subclass of tree_nut)
  data/foodon_map.csv         every food -> one FoodOn class (FoodOn release 2018-11-01)
  data/nutrient_provenance.csv  rebuilt for all foods

STATUS OF THE INGREDIENT LISTS: they were written from the SR Legacy food
description and typical recipes, mapped onto foods that exist in the KG, and
are marked status=to-verify. The author must check each list (for example
against FNDDS ingredient tables or product labels) before the results are
reported. Composite foods carry no allergen tags of their own: their allergens
come only from their ingredients, which is what the hierarchy ablation tests.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
NUTRIENT_NBR = {
    "energy_kcal": "208", "protein_g": "203", "carbs_g": "205", "fat_g": "204",
    "sat_fat_g": "606", "fiber_g": "291", "sugar_g": "269", "sodium_mg": "307",
    "potassium_mg": "306", "phosphorus_mg": "305", "calcium_mg": "301",
    "iron_mg": "303", "vitamin_k_ug": "430", "vitamin_d_ug": "328",
}
VITD_IU_NBR = "324"   # fallback: vitamin D in IU / 40 when the microgram value is not reported

# classes changed for the coeliac rule (wheat foods move under gluten_cereal)
CLASS_OVERRIDES = {"F04": "wheat_product", "F06": "wheat_product"}

# id, name, fdc_id, serving_g, max_servings, class, allergens, meal_slots
INGREDIENT_FOODS = [
    ("F51", "Mozzarella cheese (whole milk)", "170845", 28, 2, "fresh_cheese", "milk", "L|D|S"),
    ("F52", "Pine nuts (dried)", "170591", 15, 2, "tree_nut_food", "pine_nut", "S"),
    ("F53", "Raisins (seedless)", "168165", 40, 2, "fruit", "", "B|S"),
    ("F54", "Butter (salted)", "173410", 5, 2, "dairy", "milk", "B|L|D"),
    ("F55", "Pollock (Alaska, cooked)", "173726", 100, 2, "fish_seafood", "fish", "L|D"),
    # v4: gluten-containing cereals for the coeliac rule (hierarchy and ingredient closure)
    ("F56", "Barley (pearled, cooked)", "170285", 150, 2, "barley_product", "", "L|D"),
    ("F57", "Rye bread", "172684", 32, 3, "rye_product", "", "B|L"),
    ("F58", "Couscous (cooked)", "169700", 150, 2, "wheat_product", "", "L|D"),
]

# id, name, fdc_id, serving_g, max_servings, meal_slots, ingredients
COMPOSITES = [
    ("C01", "Trail mix (regular, unsalted)", "170654", 30, 2, "S", ["F11", "F14", "F17", "F53"]),
    ("C02", "Pesto sauce (refrigerated)", "171579", 30, 1, "L|D", ["F50", "F42", "F52"]),
    ("C03", "Hummus (home prepared)", "172454", 60, 2, "L|S", ["F08", "F50"]),
    ("C04", "Granola bar (hard, almond)", "167543", 24, 2, "B|S", ["F03", "F14"]),
    ("C05", "Fish sticks (frozen, prepared)", "174195", 100, 1, "L|D", ["F55", "F04"]),
    ("C06", "Almond milk (unsweetened)", "174832", 240, 2, "B|S", ["F14"]),
    ("C07", "Macaroni and cheese (prepared)", "169770", 200, 1, "L|D", ["F06", "F40", "F38", "F54"]),
    ("C08", "Cheese pizza (regular crust)", "170317", 100, 2, "L|D", ["F04", "F51", "F26"]),
    ("C09", "Peanut butter cookies", "172727", 30, 2, "S", ["F12", "F04", "F43", "F54"]),
    ("C10", "Tuna salad", "175160", 100, 1, "L|D", ["F48", "F43"]),
    ("C11", "Omelet (whole egg)", "172185", 100, 1, "B", ["F43", "F54"]),
    ("C12", "Cheese lasagna (frozen)", "168960", 200, 1, "L|D", ["F06", "F51", "F41", "F26"]),
    ("C13", "Cashew butter (unsalted)", "170163", 16, 2, "B|S", ["F15"]),
    ("C14", "Almond paste", "170160", 20, 1, "S", ["F14"]),
    ("C15", "Minestrone soup (chunky)", "171550", 240, 1, "L|D", ["F09", "F06", "F26", "F22", "F25"]),
    ("C16", "Bean burrito", "170734", 200, 1, "L|D", ["F09", "F04", "F40", "F25"]),
    # v4: composites that reach gluten only through an ingredient
    ("C17", "Mushroom barley soup (prepared)", "172914", 240, 1, "L|D", ["F56", "F31", "F25", "F22"]),
    ("C18", "Beef barley soup (ready to serve)", "174073", 240, 1, "L|D", ["F56", "F46", "F22", "F25"]),
    ("C19", "Rye crackers with cheese filling", "172743", 28, 2, "S", ["F57", "F40"]),
]

# food_id -> (FoodOn id, label, note). Organism-based classes from the
# "food product by organism" subtree where one exists.
FOODON = {
    "F01": ("FOODON_00001185", "rice food product", ""), "F02": ("FOODON_00001185", "rice food product", ""),
    "F03": ("FOODON_00001189", "oat food product", ""),
    "F04": ("FOODON_00001141", "wheat based food product", ""), "F05": ("FOODON_00001192", "quinoa food product", ""),
    "F06": ("FOODON_00001141", "wheat based food product", ""), "F07": ("FOODON_00001195", "lentil food product", ""),
    "F08": ("FOODON_00001199", "chickpea food product", ""),
    "F09": ("FOODON_00001757", "common bean vegetable food product", ""),
    "F10": ("FOODON_03304996", "soybean (whole or fragments) food product", ""),
    "F11": ("FOODON_00002099", "peanut food product", ""), "F12": ("FOODON_00002099", "peanut food product", ""),
    "F13": ("FOODON_03304996", "soybean (whole or fragments) food product", ""),
    "F14": ("FOODON_00001587", "almond nut food product", ""), "F15": ("FOODON_00001688", "cashew nut food product", ""),
    "F16": ("FOODON_00002338", "walnut food product", ""), "F17": ("FOODON_00002294", "sunflower food product", ""),
    "F18": ("FOODON_00001173", "plant seed food product", "no chia class in FoodOn 2018-11-01"),
    "F19": ("FOODON_00002269", "spinach food product", ""), "F20": ("FOODON_00001981", "kale vegetable food product", ""),
    "F21": ("FOODON_00001666", "broccoli vegetable food product", ""), "F22": ("FOODON_00001687", "carrot food product", ""),
    "F23": ("FOODON_00001148", "potato food product", ""),
    "F24": ("FOODON_00002297", "sweet potato vegetable food product", ""),
    "F25": ("FOODON_00002069", "onion food product", ""), "F26": ("FOODON_00001164", "tomato vegetable food product", ""),
    "F27": ("FOODON_00001795", "cucumber vegetable food product", ""),
    "F28": ("FOODON_00001935", "green bell pepper vegetable food product", "closest class; no red bell pepper"),
    "F29": ("FOODON_00001703", "cauliflower vegetable food product", ""),
    "F30": ("FOODON_00002296", "sweet pea vegetable food product", ""),
    "F31": ("FOODON_00002434", "mushroom food product", ""), "F32": ("FOODON_00001611", "apple food product", ""),
    "F33": ("FOODON_00001628", "banana food product", ""), "F34": ("FOODON_00002071", "orange food product", ""),
    "F35": ("FOODON_00001656", "blueberry food product", ""), "F36": ("FOODON_00002282", "strawberry food product", ""),
    "F37": ("FOODON_00001625", "avocado vegetable food product", ""),
    "F38": ("FOODON_00001042", "bovine milk beverage", ""), "F39": ("FOODON_00001014", "yogurt food product", ""),
    "F40": ("FOODON_00001027", "cheddar cheese food product", ""), "F41": ("FOODON_03301605", "cottage cheese", ""),
    "F42": ("FOODON_03302978", "parmesan cheese (grated)", ""), "F43": ("FOODON_00001275", "hen egg food product", ""),
    "F44": ("FOODON_00001040", "chicken meat food product", ""), "F45": ("FOODON_00001286", "turkey meat food product", ""),
    "F46": ("FOODON_00001134", "bovine meat food product", ""), "F47": ("FOODON_00001623", "atlantic salmon food product", ""),
    "F48": ("FOODON_00002320", "tuna food product", ""), "F49": ("FOODON_00001750", "cod food product", ""),
    "F50": ("FOODON_00002065", "olive fat or oil refined food product", ""),
    "F51": ("FOODON_03301788", "mozzarella cheese (made with whole milk, natural)", ""),
    "F52": ("FOODON_00002280", "stone pine nut food product", ""), "F53": ("FOODON_03301283", "raisin (whole)", ""),
    "F54": ("FOODON_03301777", "butter (unsalted)", "closest class; salted butter not separate"),
    "F55": ("FOODON_03301079", "pollock (raw)", ""),
    "F56": ("FOODON_00001191", "barley food product", ""),
    "F57": ("FOODON_00002214", "rye bread food product", "FoodOn places rye bread under wheat based food product"),
    "F58": ("FOODON_03303207", "couscous", ""),
}


def _read(p: Path) -> tuple[list[str], list[dict]]:
    with open(p, newline="", encoding="utf-8") as fh:
        r = csv.DictReader(fh)
        return list(r.fieldnames or []), list(r)


def _write(p: Path, fields: list[str], rows: list[dict]) -> None:
    with open(p, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fdc-dir", default=str(DATA / "FoodData_Central_sr_legacy_food_csv_2018-04"
                                              / "FoodData_Central_sr_legacy_food_csv_2018-04"))
    args = ap.parse_args()
    fdc = Path(args.fdc_dir)

    with open(fdc / "nutrient.csv", newline="", encoding="utf-8") as fh:
        nbr_to_id = {r["nutrient_nbr"].strip(): r["id"] for r in csv.DictReader(fh) if r.get("nutrient_nbr")}
    id_to_col = {nbr_to_id[n]: c for c, n in NUTRIENT_NBR.items() if n in nbr_to_id}

    fields, foods = _read(DATA / "foods.csv")
    keep = [r for r in foods if not (r["food_id"].startswith("C") or r["food_id"] in {f[0] for f in INGREDIENT_FOODS})]
    price = {r["food_id"]: float(r["price_per_100g"]) for r in keep if r["price_per_100g"]}

    new_rows = []
    for fid, name, fdc_id, sg, ms, cls, alg, slots in INGREDIENT_FOODS:
        new_rows.append(dict(food_id=fid, name=name, fdc_id=fdc_id, serving_g=sg, max_servings=ms,
                             price_per_100g="", **{"class": cls}, allergens=alg, meal_slots=slots))
    for cid, name, fdc_id, sg, ms, slots, ingr in COMPOSITES:
        new_rows.append(dict(food_id=cid, name=name, fdc_id=fdc_id, serving_g=sg, max_servings=ms,
                             price_per_100g="", **{"class": "mixed_dish"}, allergens="", meal_slots=slots))

    for r in keep:
        r["class"] = CLASS_OVERRIDES.get(r["food_id"], r["class"])
    if "vitamin_d_ug" not in fields:
        fields.append("vitamin_d_ug")
    wanted = {r["fdc_id"] for r in new_rows} | {r["fdc_id"] for r in keep}
    vals: dict[str, dict[str, float]] = {}
    with open(fdc / "food_nutrient.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if r["fdc_id"] in wanted and r["nutrient_id"] in id_to_col:
                vals.setdefault(r["fdc_id"], {})[id_to_col[r["nutrient_id"]]] = float(r["amount"])
            elif r["fdc_id"] in wanted and r["nutrient_id"] == nbr_to_id.get(VITD_IU_NBR):
                vals.setdefault(r["fdc_id"], {}).setdefault("_vitd_iu", float(r["amount"]))
    for v in vals.values():   # microgram value first, then IU / 40
        if "vitamin_d_ug" not in v and "_vitd_iu" in v:
            v["vitamin_d_ug"] = v["_vitd_iu"] / 40.0

    # prices: ingredient foods get the median price of their class in the core table;
    # composites the mean price of their ingredients (documented as derived, not observed)
    cls_of = {r["food_id"]: r["class"] for r in keep}
    for r in new_rows:
        if r["food_id"].startswith("F"):
            same = sorted(price[f] for f, c in cls_of.items() if c == r["class"] and f in price)
            r["price_per_100g"] = f"{same[len(same) // 2]:.2f}" if same else "1.00"
            price[r["food_id"]] = float(r["price_per_100g"])
    for r in new_rows:
        if r["food_id"].startswith("C"):
            ingr = next(c[6] for c in COMPOSITES if c[0] == r["food_id"])
            r["price_per_100g"] = f"{sum(price[i] for i in ingr) / len(ingr):.2f}"

    provenance_rows = []
    _, old_prov = _read(DATA / "nutrient_provenance.csv")
    provenance_rows += [p for p in old_prov if p["food_id"] in {r["food_id"] for r in keep}
                        and p["nutrient_id"] != "vitamin_d_ug"]
    for r in keep:   # vitamin D added in v4 for the core foods, from the same SR Legacy record
        got = vals.get(r["fdc_id"], {})
        r["vitamin_d_ug"] = f"{got['vitamin_d_ug']:g}" if "vitamin_d_ug" in got else "0"
        provenance_rows.append({"food_id": r["food_id"], "nutrient_id": "vitamin_d_ug", "fdc_id": r["fdc_id"],
                                "source": "USDA FDC SR Legacy 2018-04" if "vitamin_d_ug" in got
                                else "imputed as 0 (not reported in SR Legacy)"})
    for r in new_rows:
        got = vals.get(r["fdc_id"], {})
        for c in NUTRIENT_NBR:
            r[c] = f"{got[c]:g}" if c in got else "0"
            provenance_rows.append({"food_id": r["food_id"], "nutrient_id": c, "fdc_id": r["fdc_id"],
                                    "source": "USDA FDC SR Legacy 2018-04" if c in got
                                    else "imputed as 0 (not reported in SR Legacy)"})
    _write(DATA / "foods.csv", fields, keep + new_rows)
    _write(DATA / "nutrient_provenance.csv", ["food_id", "nutrient_id", "fdc_id", "source"], provenance_rows)

    ingr_rows = [{"food_id": c[0], "ingredient_id": i,
                  "source": "SR Legacy description and typical recipe (mapped to KG foods)",
                  "status": "to-verify"} for c in COMPOSITES for i in c[6]]
    _write(DATA / "food_ingredients.csv", ["food_id", "ingredient_id", "source", "status"], ingr_rows)

    cf, classes = _read(DATA / "food_classes.csv")
    for cid, lab, par in [("mixed_dish", "Mixed dish or composite food", "food"),
                          ("gluten_cereal", "Gluten-containing cereal (wheat, barley, rye)", "grain"),
                          ("wheat_product", "Wheat product", "gluten_cereal"),
                          ("barley_product", "Barley product", "gluten_cereal"),
                          ("rye_product", "Rye product", "gluten_cereal")]:
        if not any(r["class_id"] == cid for r in classes):
            classes.append({"class_id": cid, "label": lab, "parent": par})
    _write(DATA / "food_classes.csv", cf, classes)
    af, alls = _read(DATA / "allergens.csv")
    if not any(r["allergen_id"] == "pine_nut" for r in alls):
        alls.append({"allergen_id": "pine_nut", "label": "Pine nut", "parent": "tree_nut", "list": "",
                     "aliases": "pine nuts"})
        _write(DATA / "allergens.csv", af, alls)

    map_rows = [{"food_id": f, "foodon_id": v[0], "foodon_label": v[1], "note": v[2]} for f, v in FOODON.items()]
    map_rows += [{"food_id": c[0], "foodon_id": "", "foodon_label": "",
                  "note": "composite: gold status follows its ingredients"} for c in COMPOSITES]
    _write(DATA / "foodon_map.csv", ["food_id", "foodon_id", "foodon_label", "note"], map_rows)

    missing = {r["food_id"]: [c for c in NUTRIENT_NBR if c not in vals.get(r["fdc_id"], {})] for r in new_rows}
    for fid, m in missing.items():
        if m:
            print(f"{fid}: not in SR Legacy -> 0 for {m}")
    print(f"foods: {len(keep)} kept + {len(new_rows)} added; {len(ingr_rows)} ingredient links")


if __name__ == "__main__":
    main()
