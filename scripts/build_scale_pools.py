"""Build larger food pools from USDA SR Legacy for the scalability experiment.

Each pool is a copy of data/ whose foods.csv is replaced by N SR Legacy foods (stratified over
food groups, fixed seed). The SR food group becomes a KG class placed under the existing class
tree (e.g. "Beef Products" -> red_meat), so diet and allergy rules still reach the new foods.
Allergen tags come from keywords in the food description. These pools test compile and solve
time only: their tags and prices are rough and they are not used for any safety metric.

Usage: python scripts/build_scale_pools.py --sizes 50 500 2000 0   (0 = every eligible food)
"""
from __future__ import annotations

import argparse
import csv
import random
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SR = ROOT / "data" / "FoodData_Central_sr_legacy_food_csv_2018-04" / "FoodData_Central_sr_legacy_food_csv_2018-04"
NBR = {"energy_kcal": "208", "protein_g": "203", "carbs_g": "205", "fat_g": "204", "sat_fat_g": "606",
       "fiber_g": "291", "sugar_g": "269", "sodium_mg": "307", "potassium_mg": "306", "phosphorus_mg": "305",
       "calcium_mg": "301", "iron_mg": "303", "vitamin_k_ug": "430",
       "vitamin_d_ug": "328", "zinc_mg": "309"}
# cereal foods whose description names a gluten grain go under gluten_cereal (rough keyword rule; timing only)
GLUTEN_WORDS = r"\b(wheat|barley|rye|bulgur|couscous|semolina|spelt|durum)\b"
# SR food group -> (new class id, parent class in the KG, meal slots, price per 100 g)
GROUPS = {
    "Dairy and Egg Products": ("sr_dairy_egg", "dairy", "B|L|D|S", 0.9),
    "Spices and Herbs": None, "Baby Foods": None, "Fats and Oils": ("sr_fats", "plant_oil", "L|D", 0.8),
    "Poultry Products": ("sr_poultry", "poultry", "L|D", 1.0),
    "Soups, Sauces, and Gravies": ("sr_soups", "mixed_dish", "L|D", 0.6),
    "Sausages and Luncheon Meats": ("sr_sausages", "red_meat", "B|L|D", 1.2),
    "Breakfast Cereals": ("sr_cereals", "grain", "B|S", 0.7),
    "Fruits and Fruit Juices": ("sr_fruits", "fruit", "B|L|D|S", 0.5),
    "Pork Products": ("sr_pork", "red_meat", "L|D", 1.1),
    "Vegetables and Vegetable Products": ("sr_vegetables", "other_vegetable", "L|D|S", 0.4),
    "Nut and Seed Products": ("sr_nuts_seeds", "nut_seed", "B|S", 1.6),
    "Beef Products": ("sr_beef", "red_meat", "L|D", 1.5),
    "Beverages": None, "Finfish and Shellfish Products": ("sr_fish", "fish_seafood", "L|D", 1.8),
    "Legumes and Legume Products": ("sr_legumes", "legume", "L|D|S", 0.4),
    "Lamb, Veal, and Game Products": ("sr_lamb_game", "red_meat", "L|D", 2.0),
    "Baked Products": ("sr_baked", "grain", "B|L|S", 0.6),
    "Sweets": None, "Cereal Grains and Pasta": ("sr_grains", "grain", "B|L|D", 0.3),
    "Fast Foods": ("sr_fast_foods", "mixed_dish", "L|D", 1.0),
    "Meals, Entrees, and Side Dishes": ("sr_meals", "mixed_dish", "L|D", 0.9),
    "Snacks": ("sr_snacks", "food", "S", 0.9),
    "American Indian/Alaska Native Foods": None, "Restaurant Foods": ("sr_restaurant", "mixed_dish", "L|D", 1.2),
    "Branded Food Products Database": None, "Quality Control Materials": None, "Alcoholic Beverages": None,
}
ALLERGEN_WORDS = {"milk": r"\b(milk|cheese|yogurt|cream|butter|whey)\b", "egg": r"\begg",
                  "peanut": r"\bpeanut", "almond": r"\balmond", "cashew": r"\bcashew", "walnut": r"\bwalnut",
                  "pine_nut": r"\bpine ?nut", "tree_nut": r"\b(pecan|hazelnut|pistachio|macadamia|brazil ?nut)",
                  "salmon": r"\bsalmon", "tuna": r"\btuna", "cod": r"\bcod\b", "fish": r"\bfish\b"}


def load_sr() -> list[dict]:
    with open(SR / "food_category.csv", newline="", encoding="utf-8") as fh:
        cats = {r["id"]: r["description"] for r in csv.DictReader(fh)}
    with open(SR / "nutrient.csv", newline="", encoding="utf-8") as fh:
        nbr_to_id = {r["nutrient_nbr"].strip(): r["id"] for r in csv.DictReader(fh) if r.get("nutrient_nbr")}
    id_to_col = {nbr_to_id[n]: col for col, n in NBR.items() if n in nbr_to_id}
    vals: dict[str, dict] = {}
    with open(SR / "food_nutrient.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            col = id_to_col.get(r["nutrient_id"])
            if col:
                vals.setdefault(r["fdc_id"], {})[col] = float(r["amount"])
    foods = []
    with open(SR / "food.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            g = GROUPS.get(cats.get(r["food_category_id"], ""))
            v = vals.get(r["fdc_id"], {})
            if not g or v.get("energy_kcal", 0) <= 0 or "protein_g" not in v:
                continue
            foods.append({"fdc_id": r["fdc_id"], "name": r["description"][:80], "group": g, "nut": v})
    return foods


def write_pool(foods: list[dict], n: int, out: Path, seed: int = 11) -> int:
    rng = random.Random(seed)
    if n and n < len(foods):
        by_group: dict[str, list] = {}
        for f in foods:
            by_group.setdefault(f["group"][0], []).append(f)
        pick: list[dict] = []
        groups = sorted(by_group)
        while len(pick) < n:  # round-robin over groups
            for g in groups:
                if by_group[g] and len(pick) < n:
                    pick.append(by_group[g].pop(rng.randrange(len(by_group[g]))))
        foods = pick
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(ROOT / "data", out, ignore=shutil.ignore_patterns("FoodData_Central*", "foodkg", "gold"))
    (out / "food_ingredients.csv").write_text("food_id,ingredient_id,source,status\n", encoding="utf-8")
    with open(ROOT / "data" / "substitutes.csv", encoding="utf-8") as fh:  # header only (ids differ)
        (out / "substitutes.csv").write_text(fh.readline(), encoding="utf-8")
    with open(out / "food_classes.csv", "a", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        for cls, parent, _, _ in sorted({g for g in GROUPS.values() if g}):
            w.writerow([cls, cls.replace("sr_", "SR ").replace("_", " "), parent])
        w.writerow(["sr_gluten", "SR food naming a gluten grain", "gluten_cereal"])
    cols = ["food_id", "name", "fdc_id", "serving_g", "max_servings", "price_per_100g", "class", "allergens",
            "meal_slots"] + list(NBR)
    with open(out / "foods.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for i, f in enumerate(foods, 1):
            cls, _, slots, price = f["group"]
            if re.search(GLUTEN_WORDS, f["name"], re.I) and cls in ("sr_grains", "sr_baked", "sr_cereals"):
                cls = "sr_gluten"
            tags = [a for a, rx in ALLERGEN_WORDS.items() if re.search(rx, f["name"], re.I)]
            row = {"food_id": f"S{i:05d}", "name": f["name"], "fdc_id": f["fdc_id"], "serving_g": 100,
                   "max_servings": 3, "price_per_100g": round(price * rng.uniform(0.6, 1.4), 2), "class": cls,
                   "allergens": "|".join(tags), "meal_slots": slots}
            row.update({k: f["nut"].get(k, 0.0) for k in NBR})
            w.writerow(row)
    return len(foods)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", type=int, nargs="+", default=[50, 500, 2000, 0])
    ap.add_argument("--out", default=str(ROOT / "data_scale"))
    args = ap.parse_args()
    foods = load_sr()
    print(f"{len(foods)} eligible SR Legacy foods")
    for n in args.sizes:
        out = Path(args.out) / (f"n{n}" if n else "all")
        print(f"{out.name}: {write_pool(foods, n, out)} foods")


if __name__ == "__main__":
    main()
