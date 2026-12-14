"""Merge the staged foods (data/foods_staged*.csv) into the KG data tables, in one pass.

Run `propose_foods.py` first. This script changes these files in data/:

  foods.csv              + the staged foods (status to-verify); the existing foods are retagged for the new allergens
  allergens.csv          + wheat, soy, sesame, shellfish (crustacean), mollusc and subclasses
  gold/foodon_rules.csv  + one FoodOn rule per new allergen
  foodon_map.csv         + one FoodOn class per new food (label match, else a similar mapped food)
  gold/foodon_closure.csv  rebuilt for every mapped food (same procedure as build_foodon_closure.py)
  nutrient_provenance.csv  + one row per nutrient value of every new food
  foods_review.csv       NEW: one row per added food: what was derived or guessed (price, FoodOn, flags)

Everything added is derived or guessed, not verified:
  price_per_100g   median price of the same class in the existing table (the rule used for ingredient foods
                   in build_composites.py); marked "derived" in foods_review.csv
  nutrients        a value USDA does not report becomes 0 (as for the existing foods) and is marked
                   "imputed as 0" in nutrient_provenance.csv
  FoodOn class     label match on the SR description, else the most similar mapped food of the same class;
                   never adjusted to the KG tags, so the gold stays independent; the differences
                   are listed by scripts/audit_tags.py

Usage: python scripts/merge_staged_foods.py --staged data/foods_staged_v2.csv
Needs rdflib (poetry install -E data) and data/foodkg/foodon_2018-11-01.owl.
"""
from __future__ import annotations

import argparse
import csv
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
OBO = "http://purl.obolibrary.org/obo/"
sys.path.insert(0, str(ROOT / "scripts"))
from propose_foods import new_tags  # noqa: E402

NEW_ALLERGENS = [  # allergen_id, label, parent, list, aliases
    ("wheat", "Wheat", "", "FDA-9", "wheats"),
    ("soy", "Soy", "", "FDA-9", "soya|soybean|soybeans"),
    ("sesame", "Sesame", "", "FDA-9", "sesame seeds|tahini"),
    ("shellfish", "Crustacean shellfish", "", "FDA-9", "crustaceans|crustacean|shellfish"),
    ("shrimp", "Shrimp", "shellfish", "", "shrimps|prawn|prawns"),
    ("crab", "Crab", "shellfish", "", "crabs"),
    ("lobster", "Lobster", "shellfish", "", "lobsters"),
    ("mollusc", "Mollusc", "", "EU-14", "molluscs|mollusks|mollusk"),
    ("pecan", "Pecan", "tree_nut", "", "pecans"),
    ("pistachio", "Pistachio", "tree_nut", "", "pistachios"),
    ("brazil_nut", "Brazil nut", "tree_nut", "", "brazil nuts"),
]
NEW_RULES = [  # rule, owner, FoodOn include id, note
    ("allergy_wheat", "wheat", "FOODON_00001141", "wheat based food product"),
    ("allergy_soy", "soy", "FOODON_00002266", "soybean (vegetable) food product"),
    ("allergy_sesame", "sesame", "FOODON_00002232", "sesame food product"),
    ("allergy_shellfish", "shellfish", "FOODON_00001792", "crustacean food product"),
    ("allergy_shrimp", "shrimp", "FOODON_00002239", "shrimp food product"),
    ("allergy_crab", "crab", "FOODON_00001785", "crab food product"),
    ("allergy_lobster", "lobster", "FOODON_00002007", "lobster food product"),
    ("allergy_mollusc", "mollusc", "FOODON_00002044", "mollusc food product"),
    ("allergy_pecan", "pecan", "FOODON_00002107", "pecan nut food product"),
    ("allergy_pistachio", "pistachio", "FOODON_03301825", "pistachio nut (food product)"),
    ("allergy_brazil_nut", "brazil_nut", "FOODON_00001663", "brazil nut food product"),
]
SUFFIXES = ["", " food product", " nut food product", " vegetable food product", " fruit food product",
            " seed food product", " fish food product", " meat food product"]
ALIASES = [(r"\bbuckwheat\b", "FOODON_00001186"),                                # buckewheat food product (sic)
           (r"\bsesame\b", "FOODON_00002232"),                                   # sesame food product
           (r"\b(soy\w*|tofu|tempeh|miso|natto|edamame)\b", "FOODON_03304996")]  # as the existing tofu and soy milk
GROUP_WORDS = {"fish", "mollusks", "mollusk", "crustaceans", "nuts", "seeds", "beef", "pork", "lamb", "veal",
               "poultry", "cheese", "cereals", "legumes", "oil", "vegetables", "fruit", "fruits", "game meat"}
MODIFIERS = r"^(fat free|nonfat|non-fat|low fat|lowfat|reduced fat|reduced-calorie|light|lite|low sodium|reduced sodium|unsweetened|sweetened|instant|dry|cooked|raw) "
GENERIC = {"raw", "cooked", "boiled", "dried", "canned", "frozen", "unsalted", "salted", "dry", "prepared",
           "drained", "without salt", "with salt", "unprepared", "mixed species", "enriched", "unenriched",
           "all varieties", "regular", "plain", "separable lean only", "boneless", "unheated"}


def rows(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def write(path: Path, fields: list[str], data: list[dict]) -> None:
    crlf = b"\r\n" in path.read_bytes()[:4000] if path.exists() else False
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fields, lineterminator="\r\n" if crlf else "\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(data)


def singular(w: str) -> str:
    if w.endswith("ies"):
        return w[:-3] + "y"
    if w.endswith("oes"):
        return w[:-2]
    return w[:-1] if w.endswith("s") and not w.endswith("ss") else w


def candidates(desc: str) -> list[str]:
    parts = [p.strip() for p in re.sub(r"\(.*?\)", "", desc.lower()).split(",") if p.strip()]
    parts = [p for p in parts if p not in GENERIC]
    if not parts:
        return []
    p0, qs = parts[0], parts[1:3]
    while re.match(MODIFIERS, p0):
        p0 = re.sub(MODIFIERS, "", p0, count=1)
    out = []
    for q in qs:
        out += [f"{q} {p0}", f"{p0} {q}"]
    if p0 in GROUP_WORDS:     # "Fish, salmon, ...": the qualifier is the food; elsewhere it is only a detail
        out += qs
    out += [p0]
    more = []
    for c in out:
        w = c.split()
        more.append(" ".join(w[:-1] + [singular(w[-1])]))
    return list(dict.fromkeys(out + more))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--staged", default=str(DATA / "foods_staged_v2.csv"))
    ap.add_argument("--owl", default=str(DATA / "foodkg" / "foodon_2018-11-01.owl"))
    args = ap.parse_args()

    foods = rows(DATA / "foods.csv")
    fields = list(foods[0].keys())
    nut_cols = fields[fields.index("meal_slots") + 1:]
    staged = rows(Path(args.staged))
    if {r["food_id"] for r in staged} & {r["food_id"] for r in foods}:
        raise SystemExit("staged ids already in foods.csv: this merge was probably done already")
    classes = {r["class_id"]: r["parent"] for r in rows(DATA / "food_classes.csv")}

    def chain(c: str) -> list[str]:
        out = [c]
        while classes.get(out[-1]):
            out.append(classes[out[-1]])
        return out

    # ---- 1. allergen taxonomy and FoodOn rules
    al = rows(DATA / "allergens.csv")
    have = {r["allergen_id"] for r in al}
    al += [dict(zip(["allergen_id", "label", "parent", "list", "aliases"], t)) for t in NEW_ALLERGENS
           if t[0] not in have]
    write(DATA / "allergens.csv", ["allergen_id", "label", "parent", "list", "aliases"], al)
    fr = rows(DATA / "gold" / "foodon_rules.csv")
    haver = {r["rule"] for r in fr}
    fr += [{"rule": a, "kind": "allergy", "owner": o, "include": i, "exclude": "", "note": n}
           for a, o, i, n in NEW_RULES if a not in haver]
    # "seafood" in the vegetarian and Jain rules must cover crustaceans and molluscs (FoodOn's "shellfish food
    # product" does not include crab); no food of the original 77 is affected
    # FoodOn keeps poultry under "avian food product", not "meat food product", and has two egg classes
    for r in fr:
        extra = {"diet_vegetarian": ("FOODON_00001792", "FOODON_00002044", "FOODON_00001283"),
                 "diet_jain": ("FOODON_00001792", "FOODON_00002044", "FOODON_00001283"),
                 "allergy_egg": ("FOODON_00001274",),
                 "allergy_salmon": ("FOODON_00002220",)}.get(r["rule"], ())   # any salmon, not only Atlantic
        ids = r["include"].split("|")
        r["include"] = "|".join(ids + [i for i in extra if i not in ids])
    write(DATA / "gold" / "foodon_rules.csv", ["rule", "kind", "owner", "include", "exclude", "note"], fr)

    # ---- 2. retag the existing foods for the new allergens (single-ingredient foods only)
    retagged = []
    for f in foods:
        if f["food_id"].startswith("C"):
            continue
        extra = [t for t in new_tags(f["name"], f["class"]) if t not in f["allergens"].split("|")]
        if extra:
            f["allergens"] = "|".join(filter(None, f["allergens"].split("|") + extra))
            retagged.append((f["food_id"], f["name"], "+".join(extra)))

    # ---- 3. prices: median of the same class (else its nearest ancestor class with priced foods, else all)
    price_of = {f["food_id"]: float(f["price_per_100g"]) for f in foods if f["price_per_100g"]}
    cls_of = {f["food_id"]: f["class"] for f in foods}
    all_median = statistics.median(price_of.values())

    def derived_price(cls: str) -> tuple[float, str]:
        for c in chain(cls):
            vals = sorted(price_of[i] for i, k in cls_of.items() if i in price_of and c in chain(k))
            if vals:
                return vals[len(vals) // 2], c
        return all_median, "all foods"

    # ---- 4. new rows, provenance, review log
    prov = rows(DATA / "nutrient_provenance.csv")
    review, new_rows = [], []
    for s in staged:
        row = {k: s.get(k, "") for k in fields}
        price, basis = derived_price(s["class"])
        row["price_per_100g"] = f"{price:.2f}"
        flags = s["flags"]
        for k in nut_cols:
            if row[k] == "":
                row[k] = "0"
                src = "imputed as 0 (not reported in SR Legacy)"
            elif k == "vitamin_d_ug" and "vitamin D from IU" in flags:
                src = "USDA FDC SR Legacy 2018-04 (vitamin D from IU / 40)"
            else:
                src = "USDA FDC SR Legacy 2018-04"
            prov.append({"food_id": s["food_id"], "nutrient_id": k, "fdc_id": s["fdc_id"], "source": src})
        review.append({"food_id": s["food_id"], "batch": "v5.1-auto", "status": "to-verify",
                       "price_source": f"derived: median of class {basis}", "flags": flags,
                       "sr_description": s["sr_description"]})
        new_rows.append(row)
        cls_of[s["food_id"]] = s["class"]

    # ---- 5. FoodOn mapping
    import rdflib
    from rdflib.namespace import RDFS
    g = rdflib.Graph()
    g.parse(args.owl)
    label, by_label, parents = {}, {}, {}
    for sub, o in g.subject_objects(RDFS.label):
        if str(sub).startswith(OBO + "FOODON_"):
            i = str(sub)[len(OBO):]
            label[i] = str(o)
            by_label.setdefault(str(o).lower(), []).append(i)
    for sub, o in g.subject_objects(RDFS.subClassOf):
        if isinstance(o, rdflib.URIRef):
            parents.setdefault(str(sub), set()).add(str(o))

    def ancestors(i: str) -> set[str]:
        start = OBO + i
        seen, stack = {start}, [start]
        while stack:
            for p in parents.get(stack.pop(), ()):
                if p not in seen:
                    seen.add(p)
                    stack.append(p)
        return {a[len(OBO):] for a in seen if a.startswith(OBO)}

    fmap = rows(DATA / "foodon_map.csv")
    mapped = {r["food_id"]: r for r in fmap}
    name_of = {f["food_id"]: f["name"] for f in foods}
    tok = lambda t: set(re.findall(r"[a-z]{3,}", t.lower())) - {"raw", "cooked", "with", "without", "salt"}  # noqa: E731
    map_notes: dict[str, str] = {}
    for r, s in zip(new_rows, staged):
        fid, cls = r["food_id"], r["class"]
        pick, note = None, ""
        for rx, fid_on in ALIASES:   # known cases where the label match picks the wrong class
            if re.search(rx, s["sr_description"], re.I):
                pick, note = fid_on, f"auto: alias {rx}"
                break
        for c in ([] if pick else candidates(s["sr_description"])):
            for suf in SUFFIXES:
                ids = sorted(by_label.get(c + suf, []), key=lambda x: (not x.startswith("FOODON_000"), x))
                if ids:
                    pick, note = ids[0], f"auto: label match '{c + suf}'"
                    break
            if pick:
                break
        if not pick:
            donors = []
            for c in chain(cls):
                if c == "food":
                    break
                donors = [d for d in mapped if d in cls_of and c in chain(cls_of[d]) and mapped[d]["foodon_id"]]
                if donors:
                    break
            if donors:
                d = max(donors, key=lambda x: len(tok(name_of.get(x, "")) & tok(s["sr_description"])))
                pick, note = mapped[d]["foodon_id"], f"auto: no label match; same as {d} ({name_of.get(d, '')})"
        if not pick:
            raise SystemExit(f"{fid} {s['name']}: no FoodOn class found")
        # No forcing: the FoodOn class stays independent of the KG tags. Disagreements between the two are
        # listed by scripts/audit_tags.py and reviewed by hand.
        mapped[fid] = {"food_id": fid, "foodon_id": pick, "foodon_label": label.get(pick, ""), "note": note}
        fmap.append(mapped[fid])
        map_notes[fid] = note
        name_of[fid] = s["name"]
    write(DATA / "foodon_map.csv", ["food_id", "foodon_id", "foodon_label", "note"], fmap)

    closure = []
    for m in fmap:
        if m["foodon_id"]:
            if m["foodon_id"] not in label:
                raise SystemExit(f"{m['food_id']}: {m['foodon_id']} not in the ontology")
            for a in sorted(ancestors(m["foodon_id"])):
                closure.append({"food_id": m["food_id"], "foodon_id": m["foodon_id"], "ancestor_id": a,
                                "ancestor_label": label.get(a, "")})
    write(DATA / "gold" / "foodon_closure.csv", ["food_id", "foodon_id", "ancestor_id", "ancestor_label"], closure)

    # ---- 6. foods.csv and the review log
    write(DATA / "nutrient_provenance.csv", ["food_id", "nutrient_id", "fdc_id", "source"], prov)
    write(DATA / "foods.csv", fields, foods + new_rows)
    for r in review:
        r["foodon_source"] = map_notes[r["food_id"]]
    write(DATA / "foods_review.csv", ["food_id", "batch", "status", "price_source", "foodon_source", "flags",
                                      "sr_description"], review)
    print(f"foods.csv: {len(foods)} existing + {len(new_rows)} new = {len(foods) + len(new_rows)}")
    print(f"allergens: +{len(NEW_ALLERGENS)}; FoodOn rules: +{len(NEW_RULES)}; closure rows: {len(closure)}")
    print(f"existing foods retagged for new allergens: {len(retagged)}")
    for t in retagged:
        print("   ", *t)
    kinds = {"label": 0, "donor": 0}
    for n in map_notes.values():
        kinds["label" if "label match" in n else "donor"] += 1
    print("FoodOn mapping of the new foods:", kinds)


if __name__ == "__main__":
    main()
