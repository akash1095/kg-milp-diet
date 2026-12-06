"""Load the full USDA FoodData Central SR Legacy (2018-04) food table into Neo4j.

``kgdiet sr-load`` writes a reference layer next to the planner's KG, in the same
database but under its own labels, so the 50-food planner graph is untouched:

    (:SRFood)-[:IN_CATEGORY]->(:SRCategory)
    (:SRFood)-[:HAS_NUTRIENT {amount, data_points, derivation, ...}]->(:SRNutrient)
    (:SRFood)-[:HAS_PORTION]->(:SRPortion)
    (:Food)-[:SAME_AS]->(:SRFood)            planner food -> its SR Legacy record, by fdc_id

Every node also carries the label ``SRLegacy``; the planner's queries skip that label
(see cypher/templates.cypher), and ``kgdiet neo4j-load`` keeps the layer and re-links it.
Source: https://fdc.nal.usda.gov/download-datasets.html (SR Legacy, CSV).
"""
from __future__ import annotations

import csv
from pathlib import Path

from .neo4j_kg import ROOT, env, queries

BATCH = 10000
CONSTRAINTS = [("SRFood", "fdc_id"), ("SRNutrient", "id"), ("SRCategory", "id"), ("SRPortion", "id")]


def find_sr_dir(explicit: str | Path | None = None) -> Path:
    """Folder holding food.csv, sr_legacy_food.csv, food_nutrient.csv, ..."""
    if explicit:
        base = Path(explicit)
        hits = [base] if (base / "sr_legacy_food.csv").exists() else list(base.glob("**/sr_legacy_food.csv"))
        hits = [h if h.is_dir() else h.parent for h in hits]
    else:
        hits = [h.parent for h in sorted((ROOT / "data").glob("FoodData_Central_sr_legacy_food_csv_*/**/sr_legacy_food.csv"))]
    for h in hits:
        if (h / "food.csv").exists() and (h / "food_nutrient.csv").exists():
            return h
    raise FileNotFoundError("SR Legacy CSVs not found: pass --sr-dir with the unzipped "
                            "FoodData_Central_sr_legacy_food_csv folder")


def _rows(path: Path):
    with open(path, newline="", encoding="utf-8") as fh:
        yield from csv.DictReader(fh)


def _num(s: str) -> float | None:
    return float(s) if s not in ("", None) else None


def _clean(d: dict) -> dict:
    return {k: v for k, v in d.items() if v not in (None, "")}


def load_sr_legacy(driver, sr_dir: Path, database: str | None = None, log=print) -> dict:
    """Replace the SR Legacy layer in Neo4j with the CSV tables; returns Neo4j's counts."""
    database = database or env("NEO4J_DATABASE", "neo4j")

    def run(q: str, **params):
        return driver.execute_query(q, params, database_=database).records

    def write(q: str, rows: list, size: int = BATCH) -> None:
        for i in range(0, len(rows), size):
            run(q, rows=rows[i:i + size])

    ndb = {r["fdc_id"]: r["NDB_number"] for r in _rows(sr_dir / "sr_legacy_food.csv")}
    categories = {r["id"]: r for r in _rows(sr_dir / "food_category.csv")}
    foods = [{"fdc_id": int(r["fdc_id"]), "ndb_number": ndb[r["fdc_id"]], "name": r["description"],
              "data_type": r["data_type"], "published": r["publication_date"],
              "category_id": r["food_category_id"]}
             for r in _rows(sr_dir / "food.csv") if r["fdc_id"] in ndb]
    derivation = {r["id"]: r["code"] for r in _rows(sr_dir / "food_nutrient_derivation.csv")}
    unit = {r["id"]: r["name"] for r in _rows(sr_dir / "measure_unit.csv")}
    nutrient_rows = {r["id"]: r for r in _rows(sr_dir / "nutrient.csv")}

    log(f"reading food_nutrient.csv ({len(foods):,} foods)")
    amounts, used = [], set()
    for r in _rows(sr_dir / "food_nutrient.csv"):
        if r["fdc_id"] not in ndb or r["amount"] == "":
            continue
        used.add(r["nutrient_id"])
        amounts.append({"f": int(r["fdc_id"]), "n": int(r["nutrient_id"]), "p": _clean({
            "amount": float(r["amount"]), "data_points": _num(r["data_points"]),
            "derivation": derivation.get(r["derivation_id"]), "min": _num(r["min"]),
            "max": _num(r["max"]), "median": _num(r["median"]), "footnote": r["footnote"]})})
    nutrients = [{"id": int(i), "name": nutrient_rows[i]["name"], "unit": nutrient_rows[i]["unit_name"].lower(),
                  "number": nutrient_rows[i]["nutrient_nbr"], "rank": _num(nutrient_rows[i]["rank"])}
                 for i in sorted(used, key=int)]
    portions = [{"id": int(r["id"]), "f": int(r["fdc_id"]), "p": _clean({
        "seq": int(r["seq_num"]), "amount": _num(r["amount"]), "unit": unit.get(r["measure_unit_id"]),
        "description": r["portion_description"], "modifier": r["modifier"],
        "gram_weight": _num(r["gram_weight"])})}
        for r in _rows(sr_dir / "food_portion.csv") if r["fdc_id"] in ndb]

    for label, prop in CONSTRAINTS:
        run(f"CREATE CONSTRAINT sr_{label.lower()}_{prop} IF NOT EXISTS FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE")
    run("CREATE FULLTEXT INDEX sr_food_text IF NOT EXISTS FOR (n:SRFood) ON EACH [n.name]")

    log("removing the previous SR Legacy layer")
    while run("MATCH (n:SRLegacy) WITH n LIMIT 20000 DETACH DELETE n RETURN count(*) AS c")[0]["c"]:
        pass

    log(f"writing {len(foods):,} foods, {len(nutrients)} nutrients, {len(amounts):,} nutrient values, "
        f"{len(portions):,} portions")
    write("UNWIND $rows AS r CREATE (:SRCategory:SRLegacy {id: toInteger(r.id), code: r.code, name: r.description})",
          list(categories.values()))
    write("UNWIND $rows AS r CREATE (n:SRNutrient:SRLegacy) SET n = r", nutrients)
    write("""UNWIND $rows AS r CREATE (n:SRFood:SRLegacy) SET n = r {.fdc_id, .ndb_number, .name, .data_type, .published}
             WITH n, r MATCH (c:SRCategory {id: toInteger(r.category_id)}) CREATE (n)-[:IN_CATEGORY]->(c)""", foods)
    write("""UNWIND $rows AS r MATCH (f:SRFood {fdc_id: r.f}), (n:SRNutrient {id: r.n})
             CREATE (f)-[x:HAS_NUTRIENT]->(n) SET x = r.p""", amounts)
    write("""UNWIND $rows AS r MATCH (f:SRFood {fdc_id: r.f})
             CREATE (f)-[:HAS_PORTION]->(p:SRPortion:SRLegacy {id: r.id}) SET p += r.p""", portions)
    linked = relink_planner_foods(driver, database)
    log(f"linked {linked} planner foods to their SR Legacy record")

    counts = {r["label"]: r["n"] for r in run(
        "MATCH (n:SRLegacy) RETURN [l IN labels(n) WHERE l <> 'SRLegacy'][0] AS label, count(*) AS n")}
    expected = {"SRFood": len(foods), "SRNutrient": len(nutrients), "SRCategory": len(categories),
                "SRPortion": len(portions)}
    edges = run("MATCH (:SRFood)-[r:HAS_NUTRIENT]->() RETURN count(r) AS n")[0]["n"]
    if counts != expected or edges != len(amounts):
        raise RuntimeError(f"Neo4j holds {counts} and {edges} nutrient values; the CSVs have {expected} "
                           f"and {len(amounts)}")
    return {"nodes": counts, "HAS_NUTRIENT": edges, "SAME_AS": linked}


def relink_planner_foods(driver, database: str | None = None) -> int:
    """(Re)create (:Food)-[:SAME_AS]->(:SRFood) from the planner foods' fdc_id."""
    database = database or env("NEO4J_DATABASE", "neo4j")
    records = driver.execute_query(queries()["sr_link"], database_=database).records
    return records[0]["linked"] if records else 0
