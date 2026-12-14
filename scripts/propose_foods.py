"""Propose new single-ingredient foods for data/foods.csv from USDA SR Legacy (staging only).

This script never edits data/foods.csv. It writes data/foods_staged.csv: candidate rows in the same
columns as foods.csv, plus `status` (always "to-verify"), `flags` (what was guessed or missing) and
`sr_description` (the full USDA name, to compare with `name` during review).

What is filled automatically
  nutrients      USDA SR Legacy by fdc_id. A nutrient USDA does not report stays EMPTY (foods.csv
                 imputes 0 for such values; here the reviewer decides) and is named in `flags`.
  serving_g      the first household portion in food_portion.csv; 100 g if there is none.
  class          SR food category plus keywords, mapped onto the existing class tree.
  allergens      keywords on the name plus the SR category (dairy -> milk, eggs -> egg, finfish -> fish).
  meal_slots     default per food category.

What is NOT filled (a person must supply it)
  price_per_100g   no price source in the SR files: left empty.
  ingredient lists composite foods (soups, meals, snacks, fast foods) are skipped; they need real
                   ingredient lists for allergen closure.
  foodon_map.csv   one FoodOn class per food (needed by the external gold).

Selection: round-robin over classes, always filling the class with the fewest foods first, at most
--per-base foods that share the first word of the name, fixed --seed. Foods already in foods.csv
(by fdc_id) are never proposed again.

Usage:  python scripts/propose_foods.py --target-total 300
"""
from __future__ import annotations

import argparse
import csv
import random
import re
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SR = DATA / "FoodData_Central_sr_legacy_food_csv_2018-04" / "FoodData_Central_sr_legacy_food_csv_2018-04"
NBR = {"energy_kcal": "208", "protein_g": "203", "carbs_g": "205", "fat_g": "204", "sat_fat_g": "606",
       "fiber_g": "291", "sugar_g": "269", "sodium_mg": "307", "potassium_mg": "306", "phosphorus_mg": "305",
       "calcium_mg": "301", "iron_mg": "303", "vitamin_k_ug": "430", "vitamin_d_ug": "328"}
REQUIRED = ("energy_kcal", "protein_g", "carbs_g", "fat_g", "sodium_mg", "potassium_mg", "phosphorus_mg",
            "calcium_mg")
VITD_IU_NBR = "324"   # vitamin D in IU; /40 gives micrograms (same fallback as build_composites.py)

# SR category -> default meal slots. Categories not listed here are skipped
# (spices, baby foods, beverages, sweets, snacks, soups, meals, fast and restaurant foods, ...).
SLOTS = {"Dairy and Egg Products": "B|L|D|S", "Fats and Oils": "L|D", "Poultry Products": "L|D",
         "Sausages and Luncheon Meats": "B|L|D", "Fruits and Fruit Juices": "B|L|D|S",
         "Pork Products": "L|D", "Vegetables and Vegetable Products": "L|D|S", "Nut and Seed Products": "B|S",
         "Beef Products": "L|D", "Finfish and Shellfish Products": "L|D",
         "Legumes and Legume Products": "L|D|S", "Lamb, Veal, and Game Products": "L|D",
         "Cereal Grains and Pasta": "B|L|D"}
# Not proposed: "Baked Products" and "Breakfast Cereals". Their gluten, milk, egg and nut content cannot be read
# from the name (the audit showed the KG and FoodOn disagree on them); add them as composites with ingredient lists.
# skipped on purpose: not a clean single food (mixed nuts), disputed allergen status (coconut), or no class or
# allergen fits (jellyfish, frog, turtle, wheat germ oil)
EXCLUDE_NAME = (r"\b(baby|infant|formula|dietetic|imitation|substitute|supplement|energy drink|NFS|mixed nuts|"
                r"coconut|wheat germ|jellyfish|frog|turtle|meatless|meat analog|pate|eggnog|instant breakfast|"
                r"formulated|soba|gluten.free)\b")
SHELLFISH = (r"\b(shrimp|crab|lobster|crayfish|clam|oyster|mussel|scallop|squid|octopus|abalone|snail|prawn|"
             r"mollusks?|jellyfish|frog|turtle|whelk|conch|cuttlefish)\b")
NOT_MILK = (r"\b(peanut|almond|cashew|nut|seed|cocoa|shea|apple|coconut|soy|rice|oat) (butter|milk|cream)\b"
            r"|without milk|non-?dairy|milk-free|dairy-free|cream of (wheat|rice|tartar)")
GLUTEN = (r"\b(wheat|bulgur|couscous|semolina|spelt|durum|farina|seitan|pasta|macaroni|spaghetti|noodles?|"
          r"breads?|bagels?|rolls?|buns?|biscuits?|crackers?|pretzels?|muffins?|pita|tortillas?|pancakes?|"
          r"waffles?|cakes?|cookies?|pies?|croissants?|doughnuts?)\b")
NOT_GLUTEN = r"\b(gluten.free|rice|corn|oat|potato|buckwheat|quinoa|millet|sorghum|amaranth|teff)\b"
ALLERGEN_WORDS = {"peanut": r"\bpeanut", "almond": r"\balmond", "cashew": r"\bcashew", "walnut": r"\bwalnut",
                  "pine_nut": r"\bpine ?nut", "pecan": r"\bpecan", "pistachio": r"\bpistachio",
                  "brazil_nut": r"\bbrazil ?nut",
                  "tree_nut": r"\b(hazelnut|filbert|macadamia|chestnut|beechnut|butternut|hickory|pili ?nut|ginkgo)",
                  "salmon": r"\bsalmon", "tuna": r"\btuna", "cod": r"\bcod\b", "egg": r"\begg(?!plant)"}
# Allergens added in the 300-food extension (FDA-9 gaps, EU molluscs and their subclasses)
WHEAT_WORDS = r"\b(wheat|durum|semolina|bulgur|couscous|farina|spelt|seitan)\b"
SOY_WORDS = r"\b(soy\w*|soya|tofu|tempeh|miso|natto|edamame)\b"
SESAME_WORDS = r"\b(sesame|tahini)\b"
MOLLUSC_WORDS = (r"\b(clams?|oysters?|mussels?|scallops?|squid|octopus|abalone|snails?|whelks?|conch|"
                 r"cuttlefish|mollusks?|molluscs?)\b")


def new_tags(name: str, cls: str) -> list[str]:
    """Tags for the extended allergens only. Used for staged foods and to retag the existing foods."""
    n = name.lower()
    t: list[str] = []
    if (cls == "wheat_product" and not re.search(r"gluten.free|wheat.free", n)) or re.search(WHEAT_WORDS, n):
        t.append("wheat")
    if cls == "rye_product" and re.search(r"\bbread\b|\brolls?\b", n):
        t.append("wheat")   # commercial rye bread is made with wheat flour as well (FoodOn agrees)
    if re.search(SOY_WORDS, n):
        t.append("soy")
    if re.search(SESAME_WORDS, n):
        t.append("sesame")
    if cls == "fish_seafood":   # "oyster" or "crab" in other classes (a cut of meat) is not shellfish
        if re.search(r"\b(shrimps?|prawns?)\b", n):
            t.append("shrimp")
        if re.search(r"\bcrabs?\b", n):
            t.append("crab")
        if re.search(r"\blobsters?\b", n):
            t.append("lobster")
        if re.search(r"\b(crayfish|crawfish|krill|crustaceans?)\b", n) and not {"shrimp", "crab", "lobster"} & set(t):
            t.append("shellfish")
        if re.search(MOLLUSC_WORDS, n):
            t.append("mollusc")
    return t


def read(path: Path):
    with open(path, newline="", encoding="utf-8") as fh:
        yield from csv.DictReader(fh)


def classify(cat: str, name: str, flags: list[str]) -> str | None:
    n = name.lower()
    if cat == "Dairy and Egg Products":
        if re.search(r"\begg", n):
            return "egg_product"
        if re.search(r"\bcheese\b", n):
            if re.search(r"cheddar|parmesan|swiss|gouda|romano|provolone|blue|gruyere|colby|edam|monterey", n):
                return "aged_cheese"
            if re.search(r"mozzarella|ricotta|cottage|cream cheese|feta|mascarpone|neufchatel|goat", n):
                return "fresh_cheese"
            flags.append("cheese kind unclear: class cheese")
            return "cheese"
        if re.search(r"substitute|imitation|topping|whipped|creamer", n):
            return None   # non-dairy or processed look-alikes: not a clean dairy class
        return "dairy"
    if cat in ("Poultry Products",):
        return "poultry"
    if cat in ("Beef Products", "Pork Products", "Lamb, Veal, and Game Products", "Sausages and Luncheon Meats"):
        if cat.startswith("Sausages"):
            flags.append("processed meat: may contain fillers or allergens not in the name")
        return "red_meat"
    if cat == "Finfish and Shellfish Products":
        return "fish_seafood"
    if cat == "Legumes and Legume Products":
        return "legume"
    if cat == "Nut and Seed Products":
        if re.search(r"almond|cashew|walnut|pecan|hazelnut|filbert|pistachio|macadamia|brazil|pine nut|chestnut", n):
            return "tree_nut_food"
        if re.search(r"sesame|sunflower|pumpkin|squash seed|chia|flax|poppy|hemp", n):
            return "seed"
        flags.append("nut or seed kind unclear: class nut_seed")
        return "nut_seed"
    if cat == "Vegetables and Vegetable Products":
        if re.search(r"potato|carrot|beet|onion|garlic|turnip|radish|parsnip|yam|cassava|rutabaga|leek|shallot", n):
            return "root_vegetable"
        if re.search(r"spinach|kale|lettuce|collard|chard|arugula|endive|cress|mustard greens|turnip greens|"
                     r"beet greens|dandelion|watercress|cabbage|bok choy", n):
            return "leafy_green"
        return "other_vegetable"
    if cat == "Fruits and Fruit Juices":
        return "fruit"
    if cat == "Fats and Oils":
        if re.search(r"\boil\b", n) and not re.search(r"fish|cod liver|lard|tallow|dressing|spread|margarine", n):
            return "plant_oil"
        return None   # animal fats, dressings and margarines: no matching class
    if cat in ("Cereal Grains and Pasta", "Baked Products", "Breakfast Cereals"):
        if re.search(r"\bbarley\b", n):
            return "barley_product"
        if re.search(r"\brye\b", n):
            return "rye_product"
        # baked goods are made with wheat flour even when the name says oat, corn or rice
        free = re.search(r"gluten.free", n) if cat == "Baked Products" else re.search(NOT_GLUTEN, n)
        if re.search(GLUTEN, n) and not free:
            if not re.search(r"\bwheat\b", n):
                flags.append("gluten assumed from product type, not from the name: CHECK")
            return "wheat_product"
        if cat == "Baked Products":
            flags.append("baked product with no gluten word: gluten status unknown, CHECK")
        if cat == "Breakfast Cereals":
            flags.append("cereal: gluten status unknown, CHECK the label")
        return "grain"
    return None


def allergens(cat: str, cls: str, name: str, flags: list[str]) -> list[str]:
    n = name.lower()
    tags = [a for a, rx in ALLERGEN_WORDS.items() if re.search(rx, n)] + new_tags(name, cls)
    if cat == "Dairy and Egg Products":
        tags.append("egg" if re.search(r"\begg", n) else "milk")
    elif re.search(r"\b(milk|cheese|yogurt|cream|butter|whey|casein)\b", n) and not re.search(NOT_MILK, n):
        tags.append("milk")
        flags.append("milk word in a non-dairy item: CHECK")
    if cat == "Finfish and Shellfish Products":
        if not re.search(SHELLFISH, n):
            tags.append("fish")
        elif not any(t in tags for t in ("shrimp", "crab", "lobster", "shellfish", "mollusc")):
            flags.append("seafood with no allergen in the taxonomy (for example jellyfish, frog): none tagged")
    if cat == "Legumes and Legume Products" and "peanut" in tags and "peanut" not in n.split(",")[0]:
        flags.append("peanut word in a legume item: CHECK")
    if cat == "Baked Products" and not tags:
        flags.append("baked product: egg, milk and nut content unknown, CHECK")
    return sorted(set(tags))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target-total", type=int, default=300, help="foods in foods.csv plus staged (default 300)")
    ap.add_argument("--per-base", type=int, default=2, help="max foods sharing the same first word of the name")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default=str(DATA / "foods_staged.csv"))
    args = ap.parse_args()

    existing = list(read(DATA / "foods.csv"))
    have_fdc = {r["fdc_id"] for r in existing if r["fdc_id"]}
    have_class = Counter(r["class"] for r in existing)

    cats = {r["id"]: r["description"] for r in read(SR / "food_category.csv")}
    nid = {r["nutrient_nbr"].strip(): r["id"] for r in read(SR / "nutrient.csv") if r.get("nutrient_nbr")}
    col_of = {nid[n]: c for c, n in NBR.items() if n in nid}
    iu_id = nid.get(VITD_IU_NBR)
    vals: dict[str, dict] = defaultdict(dict)
    for r in read(SR / "food_nutrient.csv"):
        if r["nutrient_id"] in col_of:
            vals[r["fdc_id"]][col_of[r["nutrient_id"]]] = float(r["amount"])
        elif r["nutrient_id"] == iu_id:
            vals[r["fdc_id"]]["_vitd_iu"] = float(r["amount"])
    portion: dict[str, tuple[float, str]] = {}
    for r in read(SR / "food_portion.csv"):
        if r["gram_weight"] and (r["fdc_id"] not in portion or int(r["seq_num"] or 99) < portion[r["fdc_id"]][2]):
            desc = " ".join(x for x in (r["amount"], r["portion_description"] or r["modifier"]) if x)
            portion[r["fdc_id"]] = (float(r["gram_weight"]), desc, int(r["seq_num"] or 99))

    by_class: dict[str, list[dict]] = defaultdict(list)
    skipped_composite = 0
    for r in read(SR / "food.csv"):
        cat = cats.get(r["food_category_id"], "")
        name = r["description"]
        if cat not in SLOTS or r["fdc_id"] in have_fdc or re.search(EXCLUDE_NAME, name, re.I):
            continue
        v = vals.get(r["fdc_id"], {})
        if any(v.get(k) is None for k in REQUIRED) or v["energy_kcal"] <= 0:
            continue
        flags: list[str] = []
        cls = classify(cat, name, flags)
        if not cls:
            continue
        tags = allergens(cat, cls, name, flags)
        if ("milk" in tags or "egg" in tags) and cls not in ("dairy", "cheese", "aged_cheese", "fresh_cheese",
                                                             "egg_product"):
            skipped_composite += 1   # a plant-class food that contains milk or egg: needs an ingredient list
            continue
        if cls in ("grain", "wheat_product", "barley_product", "rye_product") and set(tags) - {"wheat"}:
            skipped_composite += 1   # a cereal or baked good with nuts, soy or sesame in it: also a composite
            continue
        row = {"food_id": "", "name": name[:80], "fdc_id": r["fdc_id"], "serving_g": 100, "max_servings": 3,
               "price_per_100g": "", "class": cls, "allergens": "|".join(tags), "meal_slots": SLOTS[cat]}
        if r["fdc_id"] in portion:
            g, d, _ = portion[r["fdc_id"]]
            row["serving_g"] = round(g)
            flags.append(f"serving from USDA portion '{d}'")
        else:
            flags.append("no USDA portion: serving 100 g")
        if re.search(r"\braw\b|\bdry\b|\bdried\b|\buncooked\b|\bunprepared\b", name, re.I) and cls in (
                "red_meat", "poultry", "fish_seafood", "legume", "grain"):
            flags.append("raw or dry as listed: serving may need a cooked entry")
        if "vitamin_d_ug" not in v and "_vitd_iu" in v:
            v["vitamin_d_ug"] = round(v["_vitd_iu"] / 40, 2)
            flags.append("vitamin D from IU / 40")
        missing = []
        for k in NBR:
            if k in v:
                row[k] = v[k]
            else:
                row[k] = ""
                missing.append(k)
        if missing:
            flags.append("nutrient not reported by USDA (left empty): " + ",".join(missing))
        row["status"] = "to-verify"
        row["flags"] = "; ".join(flags)
        row["sr_description"] = name
        row["_cat"] = cat
        by_class[cls].append(row)

    rng = random.Random(args.seed)
    for rows in by_class.values():
        rng.shuffle(rows)
    chosen: list[dict] = []
    base_used: Counter = Counter()
    count = Counter(have_class)
    need = args.target_total - len(existing)
    while len(chosen) < need:
        open_cls = [c for c in by_class if by_class[c]]
        if not open_cls:
            break
        c = min(open_cls, key=lambda k: (count[k], k))
        row = by_class[c].pop()
        base = (c, row["name"].split(",")[0].split()[0].lower())
        if base_used[base] >= args.per_base:
            continue
        base_used[base] += 1
        count[c] += 1
        chosen.append(row)

    chosen.sort(key=lambda r: (r["class"], r["name"]))
    for i, r in enumerate(chosen, 1):
        r["food_id"] = f"G{i:03d}"
    cols = ["food_id", "name", "fdc_id", "serving_g", "max_servings", "price_per_100g", "class", "allergens",
            "meal_slots"] + list(NBR) + ["status", "flags", "sr_description"]
    with open(args.out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(chosen)

    print(f"foods.csv has {len(existing)}; proposed {len(chosen)} -> {args.out}")
    print(f"skipped {skipped_composite} plant-class candidates that contain milk or egg (they need ingredient lists)")
    print("foods per class after adding (existing + staged):")
    for k, v in sorted(count.items(), key=lambda t: t[1]):
        print(f"  {k:16s} {v:3d}  (+{v - have_class[k]})")
    nflag = sum(1 for r in chosen if "CHECK" in r["flags"])
    print(f"{nflag} staged rows carry a CHECK flag; {sum(1 for r in chosen if r['allergens'])} have allergen tags")


if __name__ == "__main__":
    main()
