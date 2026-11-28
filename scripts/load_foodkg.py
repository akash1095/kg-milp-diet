# /// script
# requires-python = ">=3.10"
# dependencies = ["neo4j>=5.20", "pyoxigraph>=0.5"]
# ///
"""Load FoodKG (Haussmann et al., ISWC 2019) into Neo4j and report its schema.

Standalone: does not import kgdiet and uses its own Neo4j container (ports 7483/7696),
so the planner's graph on 7694 is never touched.

    pip install "neo4j>=5.20" "pyoxigraph>=0.5"
    python scripts/load_foodkg.py all --sample-recipes      # start Neo4j, load, report
    python scripts/load_foodkg.py report --out docs/foodkg_schema_report.md

FoodKG has three data layers plus ontologies. Sources used here:
  USDA     usda.rdf, the released TriG sample (manual download, see USDA_URL)
  FoodOn   release v2018-11-01, subtree "food product by organism" (downloaded)
  Recipes  Recipe1M layer1.json + det_ingrs.json (--recipe1m DIR; needs sign-up),
           or --sample-recipes: a few made-up recipes that only show the schema
  OWL      WhatToMake and dietary-guideline ontologies from the FoodKG repo (downloaded)

The recipe layer repeats the logic of the FoodKG repo (github.com/foodkg/foodkg.github.io):
data.py (URIs), parse.py (quantity/unit), extract-names.py and resolve.py (linking).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.request
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import quote

try:
    import pyoxigraph as ox
    from neo4j import GraphDatabase
except ImportError as exc:
    sys.exit(f'Missing dependency "{exc.name}". Run: pip install "neo4j>=5.20" "pyoxigraph>=0.5"')

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "data" / "foodkg"

USDA_URL = "https://drive.google.com/open?id=1hkitCcxnM_7R6OYuvC5zakWojlN2Xuog"
FOODON_URL = ("https://raw.githubusercontent.com/FoodOntology/foodon/v2018-11-01/"
              "imports/foodon_product_import.owl")
FOODKG_COMMIT = "e130bd2a557a0bb3df99c3a34d15412e1937cdc0"
ONTOLOGY_FILES = ["WhatToMake.rdf", "WhatToMake_FoodOn.rdf", "WhatToMake_Individuals.rdf", "dgo.owl"]
ONTOLOGY_URL = f"https://raw.githubusercontent.com/foodkg/foodkg.github.io/{FOODKG_COMMIT}/ontologies/"

CONTAINER = "foodkg-explore"
IMAGE = "neo4j:5-community"
HTTP_PORT, BOLT_PORT = 7483, 7696

OBO = "http://purl.obolibrary.org/obo/"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
OWL = "http://www.w3.org/2002/07/owl#"
SKOS = "http://www.w3.org/2004/02/skos/core#"
SIO = "http://semanticscience.org/resource/"
OIO = "http://www.geneontology.org/formats/oboInOwl#"
USDA = "http://idea.rpi.edu/heals/kb/usda#"
KB = "http://idea.rpi.edu/heals/kb/"
HAS_POSITION = "http://hadatac.org/ont/hasco#hasPosition"
FOODON_ROOT = OBO + "FOODON_00002381"  # the root FoodKG queried through Ontofox

PREFIXES = {
    OBO: "obo:", RDF: "rdf:", RDFS: "rdfs:", OWL: "owl:", SKOS: "skos:", SIO: "sio:", USDA: "usda:",
    KB: "recipe-kb:", "http://dbpedia.org/resource/": "dbr:", "http://schema.org/": "schema:",
    "http://purl.org/heals/food/": "wtm:", "http://purl.org/heals/ingredient/": "ind:",
    "http://idea.tw.rpi.edu/ontologies/heals-guidelines.owl#": "dgo:",
    "http://www.w3.org/2001/XMLSchema#": "xsd:",
}
UNIT_SYMBOLS = {  # unit IRI -> label of the term in the Units Ontology / DBpedia
    OBO + "UO_0000021": "gram", OBO + "UO_0000022": "milligram", OBO + "UO_0000023": "microgram",
    OBO + "UO_0000279": "milliunits per milliliter",
    "http://dbpedia.org/resource/Gram": "gram", "http://dbpedia.org/resource/Kcal": "kilocalorie",
}


def curie(iri: str) -> str:
    for base, prefix in sorted(PREFIXES.items(), key=lambda kv: -len(kv[0])):
        if iri.startswith(base):
            return prefix + iri[len(base):]
    return iri


def local_name(iri: str) -> str:
    return re.split(r"[#/]", iri.rstrip("#/"))[-1]


def log(message: str) -> None:
    print(f"[foodkg] {message}", flush=True)


def download(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size:
        return dest
    log(f"downloading {url}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    request = urllib.request.Request(url, headers={"User-Agent": "foodkg-loader"})
    with urllib.request.urlopen(request, timeout=300) as response, open(part, "wb") as fh:
        while chunk := response.read(1 << 20):
            fh.write(chunk)
    part.replace(dest)
    return dest


# --------------------------------------------------------------------------- Neo4j

CONSTRAINTS = [  # added by this loader; FoodKG's RDF defines no integrity constraints
    ("USDAFood", "uri"), ("USDAFood", "ndb_id"), ("Nutrient", "key"), ("Unit", "uri"), ("Portion", "id"),
    ("OntologyTerm", "uri"), ("FoodOnClass", "uri"), ("Recipe", "uri"), ("IngredientUse", "uri"),
    ("IngredientName", "uri"), ("Tag", "uri"), ("OwlTerm", "uri"), ("Axiom", "id"),
]
FULLTEXT = [
    ("usda_text", "USDAFood", ["name", "long_name"]),
    ("foodon_text", "FoodOnClass", ["label", "synonyms"]),
    ("ingredient_text", "IngredientName", ["name"]),
]


def start_neo4j(args) -> None:
    def docker(*cmd: str, check: bool = True) -> subprocess.CompletedProcess:
        result = subprocess.run(["docker", *cmd], capture_output=True, text=True)
        if check and result.returncode:
            sys.exit(f"docker {cmd[0]} failed: {result.stderr.strip()}")
        return result

    if docker("container", "inspect", CONTAINER, check=False).returncode == 0:
        docker("start", CONTAINER)
        log(f"started existing container {CONTAINER}")
    else:
        docker("run", "-d", "--name", CONTAINER,
               "-p", f"127.0.0.1:{HTTP_PORT}:7474", "-p", f"127.0.0.1:{BOLT_PORT}:7687",
               "-e", f"NEO4J_AUTH={args.user}/{args.password}",
               "-e", f"NEO4J_server_bolt_advertised__address=localhost:{BOLT_PORT}",
               "-e", "NEO4J_server_memory_heap_max__size=2G",
               "-e", "NEO4J_server_memory_pagecache_size=1G",
               "-v", f"{CONTAINER}-data:/data", IMAGE)
        log(f"created container {CONTAINER} from {IMAGE}")
    deadline = time.time() + 180
    while True:
        try:
            with connect(args) as driver:
                driver.verify_connectivity()
            break
        except Exception as exc:  # noqa: BLE001 - server still starting
            if "Unauthorized" in type(exc).__name__ or "AuthError" in type(exc).__name__:
                sys.exit(f"Neo4j rejected the password. It is fixed when the volume is first created: {exc}")
            if time.time() > deadline:
                sys.exit(f"Neo4j did not become ready: {exc}")
            time.sleep(3)
    log(f"Neo4j ready: Browser http://localhost:{HTTP_PORT}  bolt {args.uri}")


def connect(args):
    return GraphDatabase.driver(args.uri, auth=(args.user, args.password), notifications_min_severity="OFF")


def write(session, query: str, rows: list, size: int = 5000) -> None:
    for start in range(0, len(rows), size):
        session.run(query, rows=rows[start:start + size]).consume()


def reset_database(session) -> None:
    """Empty the database, but only if it is empty already or holds an earlier FoodKG load."""
    total = session.run("MATCH (n) RETURN count(n) AS c").single()["c"]
    ours = session.run("MATCH (m:FoodKGMeta) RETURN count(m) AS c").single()["c"]
    if total and not ours:
        sys.exit(f"Refusing to load: the database holds {total} nodes that this script did not create. "
                 "Point --uri at an empty database.")
    if total:
        log(f"removing the previous FoodKG load ({total:,} nodes)")
        # relationships first, so deleting hub nodes does not need one huge transaction
        while session.run("MATCH ()-[r]->() WITH r LIMIT 20000 DELETE r RETURN count(*) AS c").single()["c"]:
            pass
        while session.run("MATCH (n) WITH n LIMIT 20000 DELETE n RETURN count(*) AS c").single()["c"]:
            pass
    session.run("CREATE (:FoodKGMeta {started_at: datetime()})").consume()
    for label, prop in CONSTRAINTS:
        session.run(f"CREATE CONSTRAINT foodkg_{label.lower()}_{prop} IF NOT EXISTS "
                    f"FOR (n:{label}) REQUIRE n.{prop} IS UNIQUE").consume()
    for name, label, props in FULLTEXT:
        fields = ", ".join(f"n.{p}" for p in props)
        session.run(f"CREATE FULLTEXT INDEX {name} IF NOT EXISTS FOR (n:{label}) ON EACH [{fields}]").consume()


# --------------------------------------------------------------------------- USDA

def canonical_obo(iri: str) -> str:
    """usda.rdf was written with prefixes that drop the '_' (CHEBI15377, foodon.owl03510045)."""
    for pattern, repl in ((r"obo/CHEBI(\d+)$", r"obo/CHEBI_\1"),
                          (r"obo/foodon\.owl(\d+)$", r"obo/FOODON_\1"),
                          (r"obo/envo\.owl(\d+)$", r"obo/ENVO_\1")):
        iri = re.sub(pattern, repl, iri)
    return iri


def parse_usda(path: Path):
    """Read the TriG release. One assertion graph = one food record (or the column schema)."""
    schema: dict = defaultdict(lambda: defaultdict(set))
    records: dict = defaultdict(dict)
    positions: dict = defaultdict(dict)
    quads = 0
    with open(path, "rb") as fh:
        for quad in ox.parse(fh, format=ox.RdfFormat.TRIG):
            quads += 1
            graph = quad.graph_name.value
            kind, _, key = graph.split("#")[-1].partition("-")
            if kind not in ("assertion", "pubInfo"):
                continue
            s, p, o = quad.subject.value, sys.intern(quad.predicate.value), quad.object.value
            if "_entry-" in key:  # explicit_entry / implicit_entry: the column definitions
                if kind == "assertion":
                    schema[s][p].add(o)
            elif kind == "pubInfo":
                if p == HAS_POSITION:
                    positions[key][s] = int(o)
            else:
                records[key].setdefault(s, {}).setdefault(p, set()).add(sys.intern(o))
    return schema, records, positions, quads


def column_unit(label: str) -> str | None:
    """Unit as written in the column header; the header is more reliable than the unit IRI."""
    for marker, unit in (("micro_g", "ug"), ("mg)", "mg"), ("(g)", "g"), ("Kcal", "kcal"), (" IU", "IU")):
        if marker in label:
            return unit
    return None


def build_usda(path: Path):
    log(f"parsing {path} (about a minute)")
    schema, records, positions, quads = parse_usda(path)
    columns: dict[int, dict] = {}
    foods, amounts, portions, food_types = [], [], [], []
    id_nodes, targets, seen_nodes = set(), set(), Counter()
    vit_d_pairs = []

    for key, nodes in records.items():
        row: dict[str, dict] = {}
        for subject, props in nodes.items():
            position = positions[key].get(subject)
            if position is None:
                continue
            attr = subject.split("#")[-1].rsplit("-", 1)[0]
            value = next(iter(props.get(SIO + "hasValue", [])), None)
            if position not in columns:
                label = next((x for x in sorted(props.get(RDFS + "label", [])) if x != value), attr)
                column_key = "vit_D_IU" if attr == "vit_D" and "IU" in label else attr
                if any(c["key"] == column_key for c in columns.values()):
                    column_key = f"{attr}_{position}"
                columns[position] = {"key": column_key, "attr": attr, "label": label, "position": position,
                                     "units": sorted(props.get(SIO + "hasUnit", []))}
            row[columns[position]["key"]] = {"iri": subject, "value": value,
                                             "types": props.get(RDF + "type", set())}
            targets.update(props.get(SIO + "isAttributeOf", []))
            seen_nodes[subject] += 1
        if "id" not in row or "description" not in row:
            continue
        ndb = row["id"]["value"].zfill(5)
        uri = USDA + ndb  # the IRI FoodKG's linker uses as the target of owl:equivalentClass
        id_nodes.add(row["id"]["iri"])
        refuse = row.get("Refuse_Pct", {}).get("value")
        foods.append({"uri": uri, "ndb_id": ndb, "name": row["description"]["value"],
                      "rdf_graph": f"{USDA}assertion-{key}", "rdf_id_node": row["id"]["iri"],
                      "refuse_pct": float(refuse) if refuse not in (None, "") else None})
        for type_iri in row["description"]["types"]:
            if type_iri not in (SIO + "StatusDescriptor", USDA + "description"):
                food_types.append({"food": uri, "uri": type_iri, "canonical": canonical_obo(type_iri),
                                   "curie": curie(canonical_obo(type_iri))})
        for column in columns.values():
            cell = row.get(column["key"])
            if column["attr"] in ("id", "description", "Refuse_Pct") or column["attr"].startswith("GmWt"):
                continue
            if cell and cell["value"] not in (None, ""):
                amounts.append({"food": uri, "key": column["key"], "amount": float(cell["value"]),
                                "node": cell["iri"]})
        for seq in (1, 2):
            grams = row.get(f"GmWt_{seq}", {}).get("value")
            description = row.get(f"GmWt_Desc{seq}", {}).get("value")
            if grams not in (None, ""):
                portions.append({"food": uri, "id": f"{ndb}-{seq}", "seq": seq, "grams": float(grams),
                                 "description": description})
        if "vit_D" in row and "vit_D_IU" in row and row["vit_D"]["value"] not in (None, ""):
            vit_d_pairs.append((row["vit_D"]["value"], row["vit_D_IU"]["value"]))

    nutrients, terms, units = [], [], []
    for column in sorted(columns.values(), key=lambda c: c["position"]):
        if column["attr"] in ("id", "description", "Refuse_Pct") or column["attr"].startswith("GmWt"):
            continue
        class_iri = USDA + column["attr"]
        nutrients.append({"key": column["key"], "uri": class_iri, "label": column["label"],
                          "unit": column_unit(column["label"]),
                          "position": column["position"]})
        for unit_iri in column["units"]:
            units.append({"key": column["key"], "uri": unit_iri, "curie": curie(unit_iri),
                          "label": UNIT_SYMBOLS.get(unit_iri, local_name(unit_iri))})
        for parent in sorted(schema.get(class_iri, {}).get(RDFS + "subClassOf", [])):
            if parent != SIO + "Attribute":
                terms.append({"key": column["key"], "uri": parent, "canonical": canonical_obo(parent),
                              "curie": curie(canonical_obo(parent))})

    with_term = {t["key"] for t in terms}
    bad_iris = {t["uri"] for t in terms if t["uri"] != t["canonical"]}
    audit = {
        "usda_quads": quads,
        "usda_food_records": len(foods),
        "sio_isAttributeOf_targets": len(targets),
        "sio_isAttributeOf_targets_that_are_food_nodes": len(targets & id_nodes),
        "attribute_nodes_shared_by_several_foods": sum(1 for n in seen_nodes.values() if n > 1),
        "vitamin_D_foods_where_IU_value_equals_microgram_value":
            f"{sum(a == b for a, b in vit_d_pairs)} of {len(vit_d_pairs)}",
        "malformed_OBO_IRIs_repaired": len(bad_iris),
        "nutrient_columns": len(nutrients),
        "nutrient_columns_without_ontology_term": sum(1 for n in nutrients if n["key"] not in with_term),
    }
    return {"foods": foods, "nutrients": nutrients, "amounts": amounts, "portions": portions,
            "units": units, "terms": terms, "food_types": food_types}, audit


def load_usda(session, usda: dict) -> None:
    log(f"writing {len(usda['foods']):,} USDA foods and {len(usda['amounts']):,} nutrient values")
    write(session, "UNWIND $rows AS r CREATE (f:USDAFood) SET f = r", usda["foods"])
    write(session, "UNWIND $rows AS r CREATE (n:Nutrient) SET n = r", usda["nutrients"])
    write(session, """UNWIND $rows AS r MATCH (n:Nutrient {key: r.key})
        MERGE (u:Unit {uri: r.uri}) SET u.curie = r.curie, u.label = r.label
        MERGE (n)-[:HAS_UNIT]->(u)""", usda["units"])
    write(session, """UNWIND $rows AS r MATCH (n:Nutrient {key: r.key})
        MERGE (t:OntologyTerm {uri: r.canonical}) SET t.curie = r.curie, t.rdf_uri = r.uri
        MERGE (n)-[:SUBCLASS_OF]->(t)""", usda["terms"])
    write(session, """UNWIND $rows AS r MATCH (f:USDAFood {uri: r.food})
        MERGE (t:OntologyTerm {uri: r.canonical}) SET t.curie = r.curie, t.rdf_uri = r.uri
        MERGE (f)-[:HAS_TYPE]->(t)""", usda["food_types"])
    write(session, """UNWIND $rows AS r MATCH (f:USDAFood {uri: r.food}), (n:Nutrient {key: r.key})
        CREATE (f)-[:HAS_NUTRIENT {amount: r.amount, rdf_node: r.node}]->(n)""", usda["amounts"], 10000)
    write(session, """UNWIND $rows AS r MATCH (f:USDAFood {uri: r.food})
        CREATE (f)-[:HAS_PORTION]->(:Portion {id: r.id, seq: r.seq, grams: r.grams,
                                              description: r.description})""", usda["portions"])


def find_sr_legacy(explicit: str | None) -> Path | None:
    if explicit:
        base = Path(explicit)
        if not (base / "food.csv").exists() or not (base / "sr_legacy_food.csv").exists():
            sys.exit(f"--sr-legacy needs food.csv and sr_legacy_food.csv in {base}")
        return base
    for hit in sorted((ROOT / "data").glob("FoodData_Central_sr_legacy_food_csv_*/**/sr_legacy_food.csv")):
        if (hit.parent / "food.csv").exists():
            return hit.parent
    return None


def long_descriptions(sr_dir: Path) -> dict[str, str]:
    with open(sr_dir / "sr_legacy_food.csv", newline="", encoding="utf-8") as fh:
        ndb_of = {r["fdc_id"]: r["NDB_number"].zfill(5) for r in csv.DictReader(fh)}
    with open(sr_dir / "food.csv", newline="", encoding="utf-8") as fh:
        return {ndb_of[r["fdc_id"]]: r["description"] for r in csv.DictReader(fh) if r["fdc_id"] in ndb_of}


# --------------------------------------------------------------------------- RDF terms

def read_rdf(path: Path) -> list:
    head = path.read_bytes()[:200].lstrip()
    fmt = ox.RdfFormat.TURTLE if head.startswith((b"@", b"#")) else ox.RdfFormat.RDF_XML
    with open(path, "rb") as fh:
        return list(ox.parse(fh, format=fmt, base_iri=f"http://foodkg.local/{path.name}", lenient=True))


# --------------------------------------------------------------------------- FoodOn

def build_foodon(path: Path, root: str):
    log(f"parsing FoodOn from {path.name}")
    info: dict = defaultdict(lambda: {"label": None, "definition": None, "synonyms": set(),
                                      "deprecated": False, "parents": set()})
    for t in read_rdf(path):
        if not isinstance(t.subject, ox.NamedNode):
            continue
        s, p, o = t.subject.value, t.predicate.value, t.object
        if p == RDFS + "label":
            if info[s]["label"] is None or getattr(o, "language", None) == "en":
                info[s]["label"] = o.value
        elif p == OBO + "IAO_0000115":
            info[s]["definition"] = o.value
        elif p.startswith(OIO) and p.endswith("Synonym"):
            info[s]["synonyms"].add(o.value)
        elif p == OWL + "deprecated":
            info[s]["deprecated"] = o.value == "true"
        elif p == RDFS + "subClassOf" and isinstance(o, ox.NamedNode):
            info[s]["parents"].add(o.value)
    children = defaultdict(set)
    for iri, data in info.items():
        for parent in data["parents"]:
            children[parent].add(iri)
    if root not in info and root not in children:
        sys.exit(f"{curie(root)} is not in {path}. Current FoodOn releases retired it; "
                 "use the default 2018 file or pass --foodon-root.")
    keep, stack = {root}, [root]
    while stack:
        for child in children[stack.pop()]:
            if child not in keep:
                keep.add(child)
                stack.append(child)
    classes = [{"uri": i, "curie": curie(i), "label": info[i]["label"], "definition": info[i]["definition"],
                "synonyms": sorted(info[i]["synonyms"]), "deprecated": info[i]["deprecated"]}
               for i in sorted(keep)]
    edges = [{"child": i, "parent": p} for i in sorted(keep) for p in sorted(info[i]["parents"]) if p in keep]
    return classes, edges


def load_foodon(session, classes: list, edges: list) -> None:
    log(f"writing {len(classes):,} FoodOn classes, {len(edges):,} SUBCLASS_OF edges")
    write(session, "UNWIND $rows AS r CREATE (c:FoodOnClass) SET c = r", classes)
    write(session, """UNWIND $rows AS r MATCH (c:FoodOnClass {uri: r.child}), (p:FoodOnClass {uri: r.parent})
        CREATE (c)-[:SUBCLASS_OF]->(p)""", edges)


# --------------------------------------------------------------------------- recipes

SAMPLE_RECIPES = [  # made up for this script to show the schema; NOT Recipe1M or FoodKG data
    ("Sample Oatmeal Bowl", ["breakfast", "vegetarian"],
     [("1 cup rolled oats", "rolled oats"), ("1 cup milk", "milk"), ("1 tablespoon honey", "honey"),
      ("12 walnuts, chopped", "walnuts")]),
    ("Sample Tomato Salad", ["vegetarian", "salad"],
     [("2 tomatoes, sliced", "tomatoes"), ("1 tablespoon olive oil", "olive oil"),
      ("1 pinch salt", "salt"), ("5 basil leaves", "basil leaves")]),
    ("Sample Chicken Rice", ["dinner"],
     [("1 lb chicken breast", "chicken breast"), ("2 cups white rice", "white rice"),
      ("2 cloves garlic", "garlic"), ("1 tablespoon soy sauce", "soy sauce"), ("1 onion", "onion")]),
    ("Sample Peanut Noodles", ["dinner", "vegetarian"],
     [("8 ounces rice noodles", "rice noodles"), ("3 tablespoons peanut butter", "peanut butter"),
      ("2 tbsp soy sauce", "soy sauce"), ("1 clove garlic", "garlic")]),
    ("Sample Banana Smoothie", ["breakfast"],
     [("2 bananas", "bananas"), ("1 cup plain yogurt", "plain yogurt"), ("1/2 cup milk", "milk"),
      ("1 teaspoon vanilla extract", "vanilla extract")]),
]

COUNT_WORDS = ["one", "two", "three", "four", "a few", "around", "about", "roughly"]
UNIT_WORDS = """cup teaspoon cups tablespoon lb can ounce ounces package medium cans slice pinch dash clove
    jar ounce box whole container bunch head pint inch stalk bag envelope liter litre c. tbsp tbsp. tbs tbs.
    tsp gram grams g. ml lbs lbs. gallon gal. quart q. qt. qts.""".split()


def parse_quantity_unit(text: str) -> tuple[str, str]:
    """Port of inglib.parse.parse_ingredient_no_name, including its quirks."""
    text = re.sub(r"\(.*?\)", "", text).replace('"', "")
    lead = text.split(" ")[0]
    if lead in COUNT_WORDS:
        text = text[len(lead) + 1:].strip()
    match = re.match(r"[0-9\-/. ]+", text)
    quantity, rest = (match.group(0), text[match.end():].strip()) if match else ("", text.strip())
    lead = rest.split(" ")[0].lower()
    unit = next((lead for u in UNIT_WORDS if lead in (u + "s", u + "es", u)), "")
    if unit:  # FoodKG re-inserts "lost" slashes: "12" becomes "1/2" whenever a unit follows
        quantity = re.sub(r"([1-9])([0-9]+)", r"\1/\2", quantity)
    return quantity.strip(), unit.strip()


def iter_json_array(path: Path):
    """Yield the items of a large top-level JSON array without loading the file."""
    decoder = json.JSONDecoder()
    with open(path, encoding="utf-8", errors="replace") as fh:
        buffer = fh.read(1 << 20).lstrip()
        if not buffer.startswith("["):
            sys.exit(f"{path} is not a JSON array")
        index = 1
        while True:
            while index < len(buffer) and buffer[index] in " \t\r\n,":
                index += 1
            if buffer.startswith("]", index):
                return
            try:
                item, index = decoder.raw_decode(buffer, index)
            except json.JSONDecodeError:
                more = fh.read(1 << 20)
                if not more:
                    raise
                buffer, index = buffer[index:] + more, 0
                continue
            yield item


def read_recipe1m(directory: Path, limit: int):
    """Port of join-recipe1m-limited.py: keep only ingredients det_ingrs.json marks valid."""
    layer1, det = directory / "layer1.json", directory / "det_ingrs.json"
    for path in (layer1, det):
        if not path.exists():
            sys.exit(f"missing {path}")
    log(f"reading Recipe1M ({'all' if not limit else limit} recipes; the full set needs several GB of RAM)")
    selected = {}
    for item in iter_json_array(layer1):
        selected[item["id"]] = item
        if limit and len(selected) >= limit:
            break
    found = {}
    for item in iter_json_array(det):
        if item["id"] in selected:
            found[item["id"]] = item
            if len(found) == len(selected):
                break
    for rid, recipe in selected.items():
        if rid not in found:
            continue
        ingredients = []
        for valid, name, raw in zip(found[rid]["valid"], found[rid]["ingredients"], recipe["ingredients"]):
            if valid:
                quantity, unit = parse_quantity_unit(raw["text"])
                ingredients.append({"name": name["text"], "quantity": quantity, "unit": unit})
        yield {"id": rid, "title": recipe["title"], "url": recipe.get("url"), "ingredients": ingredients,
               "instructions": [step["text"] for step in recipe["instructions"]], "tags": []}


def sample_recipes():
    for number, (title, tags, lines) in enumerate(SAMPLE_RECIPES, 1):
        ingredients = []
        for text, name in lines:
            quantity, unit = parse_quantity_unit(text)
            ingredients.append({"name": name, "quantity": quantity, "unit": unit})
        yield {"id": f"sample-{number}", "title": title, "url": f"synthetic://foodkg-loader/{number}",
               "ingredients": ingredients, "instructions": [], "tags": tags}


def sha1(*parts) -> bytes:
    digest = hashlib.sha1()
    for part in parts:
        digest.update(part if isinstance(part, bytes) else part.encode("utf-8", errors="replace"))
    return digest.digest()


def recipe_rows(recipe: dict):
    """Mint the same IRIs as recipe-handler/data.py."""
    ing_hashes = [sha1(sha1(i["name"]), i["quantity"], i["unit"], i.get("comment", ""))
                  for i in recipe["ingredients"]]
    digest = sha1(recipe["title"], *ing_hashes, *[sha1(t) for t in recipe["tags"]], *recipe["instructions"])
    uri = f"{KB}recipe/{digest.hex()[:8]}-{quote(recipe['title'])}"
    uses: dict[str, dict] = {}
    for item in recipe["ingredients"]:
        use_uri = f"{uri}/ingredient/{quote(item['name'])}"
        row = uses.get(use_uri)
        if row is None:
            uses[use_uri] = {"recipe": uri, "uri": use_uri, "name": item["name"],
                             "name_uri": f"{KB}ingredientname/{quote(item['name'])}",
                             "quantity": item["quantity"], "unit": item["unit"],
                             "comment": item.get("comment", "")}
        else:  # same name twice in one recipe: FoodKG's IRI scheme merges them into one node
            for field in ("quantity", "unit"):
                row[field] = "; ".join(filter(None, [row[field], item[field]]))
    head = {"uri": uri, "title": recipe["title"], "source_url": recipe["url"], "recipe1m_id": recipe["id"]}
    tags = [{"recipe": uri, "uri": f"{KB}tag/{quote(t)}", "name": t} for t in recipe["tags"]]
    return head, list(uses.values()), tags


def load_recipes(session, recipes, synthetic: bool) -> dict[str, str]:
    def mark(var: str) -> str:
        return f"SET {var}:SyntheticSample" if synthetic else ""

    names: dict[str, str] = {}
    heads, uses, tags, count, use_count = [], [], [], 0, 0

    def flush() -> None:
        write(session, f"UNWIND $rows AS r MERGE (n:Recipe {{uri: r.uri}}) SET n += r {mark('n')}", heads)
        write(session, f"""UNWIND $rows AS r MATCH (rec:Recipe {{uri: r.recipe}})
            MERGE (u:IngredientUse {{uri: r.uri}})
              SET u.quantity = r.quantity, u.unit = r.unit, u.comment = r.comment {mark('u')}
            MERGE (n:IngredientName {{uri: r.name_uri}}) SET n.name = r.name {mark('n')}
            MERGE (rec)-[:USES]->(u) MERGE (u)-[:ING_NAME]->(n)""", uses)
        write(session, f"""UNWIND $rows AS r MATCH (rec:Recipe {{uri: r.recipe}})
            MERGE (t:Tag {{uri: r.uri}}) SET t.name = r.name {mark('t')}
            MERGE (rec)-[:TAGGED]->(t)""", tags)
        heads.clear(), uses.clear(), tags.clear()

    for recipe in recipes:
        head, recipe_uses, recipe_tags = recipe_rows(recipe)
        heads.append(head)
        uses.extend(recipe_uses)
        tags.extend(recipe_tags)
        for use in recipe_uses:
            names[use["name_uri"]] = use["name"]
        count, use_count = count + 1, use_count + len(recipe_uses)
        if len(heads) >= 2000:
            flush()
            log(f"  {count:,} recipes")
    flush()
    log(f"wrote {count:,} recipes, {use_count:,} ingredient uses, {len(names):,} ingredient names")
    return names


class Linker:
    """Port of resolve.Resolver: best token cosine; any shared token is enough; first best wins.

    An inverted index replaces the original scan over every candidate, with the same result.
    """

    def __init__(self, pairs: list[tuple[str, str]]):
        self.entries = []
        self.index: dict[str, list[int]] = defaultdict(list)
        for name, target in pairs:
            tokens = set(filter(None, re.split(r"[, ]", name.lower())))
            if tokens:
                for token in tokens:
                    self.index[token].append(len(self.entries))
                self.entries.append((name, target, len(tokens)))

    def resolve(self, name: str):
        query = set(name.lower().strip().split(" "))
        overlap = Counter(i for token in query for i in self.index.get(token, ()))
        best, best_score = None, 0.0
        for i in sorted(overlap):
            score = overlap[i] / (math.sqrt(len(query)) * math.sqrt(self.entries[i][2]))
            if score > best_score:
                best, best_score = i, score
        if best is None:
            return None
        return self.entries[best][1], self.entries[best][0], round(best_score, 4)


def usda_pairs(foods: list) -> list[tuple[str, str]]:
    """Port of usda/extract-names.py (without the USDA common-name column, absent from our inputs)."""
    accepted = {"01", "02", "04", "05", "06", "07", "09", "10", "11", "12", "13", "15", "16", "17", "20"}
    seen, pairs = set(), []
    for food in sorted(foods, key=lambda f: f["ndb_id"]):
        source = food.get("long_name") or food["name"]
        name = re.sub(r"\(.*?\)", "", ",".join(source.split(",")[0:3]))
        if name not in seen:
            seen.add(name)
            if food["ndb_id"][0:2] in accepted:
                pairs.append((name, food["uri"]))
    return pairs


def link_ingredients(session, names: dict, sources: dict[str, tuple[str, list]]) -> dict:
    stats = {}
    for source, (label, pairs) in sources.items():
        linker = Linker(pairs)
        rows = []
        for uri, name in names.items():
            if hit := linker.resolve(name):
                rows.append({"name": uri, "target": hit[0], "matched": hit[1], "score": hit[2]})
        write(session, f"""UNWIND $rows AS r MATCH (n:IngredientName {{uri: r.name}}), (t:{label} {{uri: r.target}})
            CREATE (n)-[:EQUIVALENT_CLASS {{source: '{source}', score: r.score, matched_name: r.matched}}]->(t)""",
              rows)
        stats[f"ingredient_names_linked_to_{source}"] = f"{len(rows)} of {len(names)}"
        stats[f"{source}_links_with_cosine_below_0.6"] = sum(1 for r in rows if r["score"] < 0.6)
        log(f"linked {len(rows):,}/{len(names):,} ingredient names to {source}")
    return stats


# --------------------------------------------------------------------------- OWL ontologies

def snake(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", re.sub(r"(?<=[a-z0-9])(?=[A-Z])", "_", name)).strip("_").upper()


def literal_value(literal):
    """Numbers and booleans become native Neo4j types so they can be compared in queries."""
    datatype = local_name(literal.datatype.value)
    try:
        if "nteger" in datatype or datatype in ("int", "long"):
            return int(literal.value)
        if datatype in ("decimal", "float", "double"):
            return float(literal.value)
    except ValueError:
        return literal.value
    if datatype == "boolean":
        return literal.value == "true"
    return literal.value


def build_ontologies(paths: list[Path]):
    triples = [t for path in paths for t in read_rdf(path)]
    about: dict = defaultdict(list)
    for t in triples:
        about[t.subject].append(t)

    def values(node, predicate):
        return [t.object for t in about.get(node, []) if t.predicate.value == predicate]

    def rdf_list(node):
        items, seen = [], set()
        while isinstance(node, ox.BlankNode) and node not in seen:
            seen.add(node)
            items += values(node, RDF + "first")
            node = next(iter(values(node, RDF + "rest")), None)
        return items

    def render(node, mentions: set, depth: int = 0) -> str:
        """Manchester-like text for a class expression."""
        if isinstance(node, ox.NamedNode):
            mentions.add(node.value)
            return curie(node.value)
        if isinstance(node, ox.Literal):
            return node.value
        if depth > 10:
            return "..."
        props = {t.predicate.value: t.object for t in about.get(node, [])}

        def sub(value):
            return render(value, mentions, depth + 1)

        for key, joiner in (("intersectionOf", " and "), ("unionOf", " or "), ("oneOf", ", ")):
            if OWL + key in props:
                text = joiner.join(sub(v) for v in rdf_list(props[OWL + key]))
                return "{" + text + "}" if key == "oneOf" else f"({text})"
        if OWL + "complementOf" in props:
            return f"not {sub(props[OWL + 'complementOf'])}"
        if OWL + "onDatatype" in props:
            facets = [f"{local_name(t.predicate.value)} {t.object.value}"
                      for item in rdf_list(props.get(OWL + "withRestrictions")) for t in about.get(item, [])]
            return f"{sub(props[OWL + 'onDatatype'])}[{', '.join(facets)}]"
        if OWL + "onProperty" in props:
            subject = sub(props[OWL + "onProperty"])
            for key, word in (("someValuesFrom", "some"), ("allValuesFrom", "only"), ("hasValue", "value")):
                if OWL + key in props:
                    return f"({subject} {word} {sub(props[OWL + key])})"
            for key, value in props.items():
                if "ardinality" in key:
                    filler = props.get(OWL + "onClass") or props.get(OWL + "onDataRange")
                    return f"({subject} {local_name(key)} {value.value}{' ' + sub(filler) if filler else ''})"
        return "[unrendered expression]"

    terms: dict[str, dict] = {}

    def term(iri: str, kind: str | None = None) -> dict:
        entry = terms.setdefault(iri, {"kinds": set(), "props": {"uri": iri, "curie": curie(iri)}})
        if kind:
            entry["kinds"].add(kind)
        return entry

    kinds = {OWL + "Class": "OwlClass", OWL + "ObjectProperty": "OwlProperty",
             OWL + "DatatypeProperty": "OwlProperty", OWL + "NamedIndividual": "Individual"}
    meta_classes = set(kinds) | {OWL + n for n in ("Ontology", "AnnotationProperty", "Restriction",
                                                   "SymmetricProperty", "AllDisjointClasses")} | {RDFS + "Datatype"}
    for t in triples:
        if t.predicate.value == RDF + "type" and isinstance(t.subject, ox.NamedNode):
            if t.object.value in kinds:
                term(t.subject.value, kinds[t.object.value])
    edges, axioms, mentions_rows = [], [], []
    annotations = {
        RDFS + "label": "label", RDF + "label": "label",  # dgo.owl also uses the non-existent rdf:label
        SKOS + "definition": "definition", RDFS + "comment": "comment",
        "http://idea.tw.rpi.edu/ontologies/heals-guidelines.owl#hasPythonRepresentation": "python_rule",
        "http://www.w3.org/ns/prov#hadPrimarySource": "source",
    }

    def add_axiom(owner: str, kind: str, node) -> None:
        mentions: set = set()
        expression = render(node, mentions)
        axiom_id = hashlib.sha1(f"{owner} {kind} {expression}".encode()).hexdigest()[:16]
        axioms.append({"id": axiom_id, "owner": owner, "kind": kind, "expression": expression})
        mentions_rows.extend({"id": axiom_id, "uri": m} for m in sorted(mentions))

    axiom_kinds = {RDFS + "subClassOf": ("subClassOf", "SUBCLASS_OF"),
                   OWL + "equivalentClass": ("equivalentClass", "EQUIVALENT_TO"),
                   OWL + "disjointWith": ("disjointWith", "DISJOINT_WITH")}
    skip = (RDF, RDFS, OWL, SKOS, "http://purl.org/dc/", "https://www.omg.org/")

    for t in triples:
        s, p, o = t.subject, t.predicate.value, t.object
        if p == RDF + "type" and isinstance(o, ox.NamedNode):
            if o.value == OWL + "AllDisjointClasses":
                members = [m.value for m in rdf_list(next(iter(values(s, OWL + "members")), None))]
                for i, left in enumerate(members):
                    for right in members[i + 1:]:
                        term(left, "OwlClass"), term(right, "OwlClass")
                        edges.append({"from": left, "to": right, "type": "DISJOINT_WITH"})
            elif o.value == OWL + "SymmetricProperty":
                term(s.value, "OwlProperty")["props"]["symmetric"] = True
            elif o.value not in meta_classes and isinstance(s, ox.NamedNode):
                term(s.value, "Individual"), term(o.value, "OwlClass")
                edges.append({"from": s.value, "to": o.value, "type": "INSTANCE_OF"})
            continue
        if not isinstance(s, ox.NamedNode):
            continue
        if p == RDF + "type":  # anonymous class, e.g. a restriction asserted on one user
            add_axiom(s.value, "type", o)
        elif p in annotations:
            if s.value in terms and o.value.strip():
                terms[s.value]["props"][annotations[p]] = o.value.strip()
        elif p in axiom_kinds:
            kind, rel = axiom_kinds[p]
            term(s.value, "OwlClass")
            if isinstance(o, ox.NamedNode):
                term(o.value, "OwlClass")
                edges.append({"from": s.value, "to": o.value, "type": rel})
            else:
                add_axiom(s.value, kind, o)
        elif p in (RDFS + "domain", RDFS + "range") and isinstance(o, ox.NamedNode):
            term(s.value, "OwlProperty"), term(o.value)
            edges.append({"from": s.value, "to": o.value, "type": local_name(p).upper()})
        elif not p.startswith(skip) and "Individual" in terms.get(s.value, {}).get("kinds", ()):
            if isinstance(o, ox.NamedNode):
                term(o.value)
                edges.append({"from": s.value, "to": o.value, "type": snake(local_name(p))})
            elif isinstance(o, ox.Literal):
                key = re.sub(r"\W", "_", local_name(p))
                terms[s.value]["props"][key] = literal_value(o)
    for row in mentions_rows:
        term(row["uri"])
    return terms, edges, axioms, mentions_rows


def load_ontologies(session, terms: dict, edges: list, axioms: list, mentions: list) -> None:
    log(f"writing {len(terms):,} ontology terms, {len(axioms):,} axioms")
    by_labels = defaultdict(list)
    for entry in terms.values():
        by_labels[":".join(["OwlTerm", *sorted(entry["kinds"])])].append(entry["props"])
    for labels, rows in by_labels.items():
        write(session, f"UNWIND $rows AS r CREATE (n:{labels}) SET n = r", rows)
    by_type = defaultdict(list)
    for edge in edges:
        by_type[edge["type"]].append(edge)
    for rel, rows in by_type.items():
        write(session, f"""UNWIND $rows AS r MATCH (a:OwlTerm {{uri: r.from}}), (b:OwlTerm {{uri: r.to}})
            MERGE (a)-[:{rel}]->(b)""", rows)
    write(session, """UNWIND $rows AS r MATCH (c:OwlTerm {uri: r.owner})
        MERGE (a:Axiom {id: r.id}) SET a.kind = r.kind, a.expression = r.expression
        MERGE (c)-[:HAS_AXIOM]->(a)""", axioms)
    write(session, """UNWIND $rows AS r MATCH (a:Axiom {id: r.id}), (t:OwlTerm {uri: r.uri})
        MERGE (a)-[:MENTIONS]->(t)""", mentions)


# --------------------------------------------------------------------------- commands

def cmd_load(args) -> None:
    skip = set(args.skip)
    usda_path = None
    if "usda" not in skip:
        candidates = [Path(args.usda)] if args.usda else [CACHE / "usda.rdf", Path.home() / "Downloads" / "usda.rdf"]
        usda_path = next((p for p in candidates if p.exists()), None)
        if usda_path is None:
            sys.exit(f"usda.rdf not found. Download it from {USDA_URL}\nthen pass --usda PATH "
                     f"or save it as {CACHE / 'usda.rdf'} (or use --skip usda).")
    if args.recipe1m and args.sample_recipes:
        sys.exit("Use either --recipe1m or --sample-recipes, so real and made-up data never mix.")
    foodon_path = None
    if "foodon" not in skip:
        foodon_path = Path(args.foodon) if args.foodon else download(FOODON_URL, CACHE / "foodon_2018-11-01.owl")
    ontology_paths = []
    if "ontologies" not in skip:
        ontology_paths = [download(ONTOLOGY_URL + n, CACHE / "ontologies" / n) for n in ONTOLOGY_FILES]

    # parse everything before touching the database
    audit: dict = {}
    usda = None
    if usda_path:
        usda, audit = build_usda(usda_path)
        sr_dir = find_sr_legacy(args.sr_legacy)
        names = long_descriptions(sr_dir) if sr_dir else {}
        for food in usda["foods"]:
            food["long_name"] = names.get(food["ndb_id"])
        audit["foods_with_long_name_from_SR_Legacy_2018"] = sum(1 for f in usda["foods"] if f["long_name"])
        if not sr_dir:
            log("no SR Legacy CSVs found: recipe linking will use the abbreviated USDA names")
    foodon = build_foodon(foodon_path, args.foodon_root) if foodon_path else None
    ontologies = build_ontologies(ontology_paths) if ontology_paths else None

    with connect(args) as driver, driver.session() as session:
        reset_database(session)
        session.run("CALL db.awaitIndexes(300)").consume()
        if usda:
            load_usda(session, usda)
        if foodon:
            load_foodon(session, *foodon)
            audit["foodon_classes"] = len(foodon[0])
        if ontologies:
            load_ontologies(session, *ontologies)
        recipes = None
        if args.recipe1m:
            recipes = read_recipe1m(Path(args.recipe1m), args.limit)
        elif args.sample_recipes:
            recipes = sample_recipes()
        if recipes is not None:
            names = load_recipes(session, recipes, args.sample_recipes)
            sources = {}
            if usda:
                sources["usda"] = ("USDAFood", usda_pairs(usda["foods"]))
            if foodon:
                sources["foodon"] = ("FoodOnClass", [(c["label"], c["uri"]) for c in foodon[0] if c["label"]])
            audit.update(link_ingredients(session, names, sources))
        audit["recipe_layer"] = ("Recipe1M" if args.recipe1m else
                                 "SYNTHETIC SAMPLE (not FoodKG data)" if args.sample_recipes else "not loaded")
        session.run("MATCH (m:FoodKGMeta) SET m.finished_at = datetime(), m.audit = $audit",
                    audit=json.dumps(audit)).consume()
    log("load finished")
    for key, value in audit.items():
        print(f"    {key}: {value}")
    print(f"\nNeo4j Browser: http://localhost:{HTTP_PORT}   user {args.user}   (password: --password / "
          "FOODKG_NEO4J_PASSWORD, default foodkg-local)")


def markdown_table(header: list[str], rows: list[list]) -> list[str]:
    def cell(value) -> str:
        return str(value).replace("|", "\\|").replace("\n", " ")

    return ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header),
            *("| " + " | ".join(cell(v) for v in row) + " |" for row in rows), ""]


def cmd_report(args) -> None:
    with connect(args) as driver, driver.session() as session:
        def rows(query: str) -> list[dict]:
            return [r.data() for r in session.run(query)]

        meta = rows("MATCH (m:FoodKGMeta) RETURN m.audit AS audit")
        if not meta:
            sys.exit("No FoodKG load in this database. Run the load command first.")
        labels = rows("""MATCH (n) WHERE NOT n:FoodKGMeta
            RETURN labels(n) AS labels, count(*) AS count ORDER BY count DESC""")
        patterns = rows("""MATCH (a)-[r]->(b) RETURN labels(a) AS a, type(r) AS rel, labels(b) AS b,
            count(*) AS count ORDER BY count DESC""")
        node_props = rows("""CALL db.schema.nodeTypeProperties() YIELD nodeLabels, propertyName, propertyTypes,
            mandatory RETURN nodeLabels, propertyName, propertyTypes, mandatory""")
        rel_props = rows("""CALL db.schema.relTypeProperties() YIELD relType, propertyName, propertyTypes,
            mandatory RETURN relType, propertyName, propertyTypes, mandatory""")
        constraints = rows("SHOW CONSTRAINTS YIELD name, type, labelsOrTypes, properties RETURN * ORDER BY name")
        axioms = rows("""MATCH (c:OwlTerm)-[:HAS_AXIOM]->(a:Axiom)
            RETURN c.curie AS cls, a.kind AS kind, a.expression AS expression ORDER BY cls, kind""")
        disjoint = rows("""MATCH (a:OwlTerm)-[:DISJOINT_WITH]->(b) RETURN a.curie AS a, b.curie AS b ORDER BY a, b""")
        rules = rows("""MATCH (c:OwlTerm) WHERE c.python_rule IS NOT NULL OR c.source IS NOT NULL
            RETURN c.curie AS cls, c.label AS label, c.python_rule AS rule, c.source AS source ORDER BY cls""")
        domains = rows("""MATCH (p:OwlProperty) OPTIONAL MATCH (p)-[:DOMAIN]->(d) OPTIONAL MATCH (p)-[:RANGE]->(r)
            RETURN p.curie AS property, collect(DISTINCT d.curie) AS domain, collect(DISTINCT r.curie) AS range,
                   coalesce(p.symmetric, false) AS symmetric ORDER BY property""")

    def primary(label_list: list[str]) -> str:
        specific = [x for x in label_list if x not in ("OwlTerm", "SyntheticSample")]
        return sorted(specific or label_list)[0]

    def label_text(label_list: list[str]) -> str:
        return ":".join(sorted(label_list, key=lambda x: (x == "SyntheticSample", x != "OwlTerm", x)))

    merged = Counter()
    for p in patterns:
        merged[(primary(p["a"]), p["rel"], primary(p["b"]))] += p["count"]

    out = ["# FoodKG in Neo4j: live schema report", "",
           "Generated by `scripts/load_foodkg.py report` from the loaded graph.", "", "## Diagram", "",
           "```mermaid", "flowchart LR"]
    out += [f"    {a} -->|{rel}| {b}" for (a, rel, b) in sorted(merged)]
    out += ["```", "", "## Node labels", ""]
    out += markdown_table(["Labels", "Nodes"], [[label_text(r["labels"]), f"{r['count']:,}"] for r in labels])
    out += ["## Relationship patterns", ""]
    out += markdown_table(["From", "Relationship", "To", "Count"],
                          [[a, rel, b, f"{c:,}"] for (a, rel, b), c in merged.most_common()])
    out += ["## Node properties", ""]
    out += markdown_table(["Labels", "Property", "Type", "On every node"], sorted(
        [label_text(r["nodeLabels"]), r["propertyName"], ", ".join(r["propertyTypes"] or []), r["mandatory"]]
        for r in node_props if r["propertyName"] and "FoodKGMeta" not in r["nodeLabels"]))
    out += ["## Relationship properties", ""]
    out += markdown_table(["Relationship", "Property", "Type", "On every edge"], sorted(
        [r["relType"].strip(":`"), r["propertyName"], ", ".join(r["propertyTypes"] or []), r["mandatory"]]
        for r in rel_props if r["propertyName"]))
    out += ["## Database constraints (added by the loader, not part of FoodKG)", ""]
    out += markdown_table(["Name", "Type", "Label", "Property"], [
        [r["name"], r["type"], ", ".join(r["labelsOrTypes"]), ", ".join(r["properties"])] for r in constraints])
    out += ["## OWL axioms (from the FoodKG repo ontologies)", ""]
    out += markdown_table(["Class or individual", "Axiom", "Expression"],
                          [[r["cls"], r["kind"], r["expression"]] for r in axioms])
    out += ["## Guideline rules and sources (annotations in dgo.owl)", ""]
    out += markdown_table(["Class", "Label", "Machine-readable rule", "Source"], [
        [r["cls"], r["label"] or "", " ".join((r["rule"] or "").split()), r["source"] or ""] for r in rules])
    out += ["## Disjoint classes", ""]
    out += markdown_table(["Class", "Disjoint with"], [[r["a"], r["b"]] for r in disjoint])
    out += ["## OWL properties", ""]
    out += markdown_table(["Property", "Domain", "Range", "Symmetric"], [
        [r["property"], ", ".join(r["domain"]), ", ".join(r["range"]), r["symmetric"]] for r in domains])
    out += ["## Load checks", ""]
    out += markdown_table(["Check", "Result"], [[k, v] for k, v in json.loads(meta[0]["audit"] or "{}").items()])
    text = "\n".join(out)
    if args.out:
        path = Path(args.out)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        log(f"report written to {path}")
    else:
        print(text)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["up", "load", "report", "all"],
                    help="up: start Neo4j; load: build the graph; report: print the schema; all: the three in order")
    ap.add_argument("--uri", default=os.environ.get("FOODKG_NEO4J_URI", f"bolt://localhost:{BOLT_PORT}"))
    ap.add_argument("--user", default="neo4j")
    ap.add_argument("--password", default=os.environ.get("FOODKG_NEO4J_PASSWORD", "foodkg-local"))
    ap.add_argument("--usda", help="path to usda.rdf (default: data/foodkg/ then ~/Downloads)")
    ap.add_argument("--sr-legacy", help="folder with food.csv and sr_legacy_food.csv (default: found under data/)")
    ap.add_argument("--foodon", help="local FoodOn OWL file instead of the 2018 download")
    ap.add_argument("--foodon-root", default=FOODON_ROOT, help="root class of the FoodOn subtree to load")
    ap.add_argument("--recipe1m", help="folder with layer1.json and det_ingrs.json")
    ap.add_argument("--limit", type=int, default=1000, help="Recipe1M recipes to load; 0 = all (default 1000)")
    ap.add_argument("--sample-recipes", action="store_true", help="load 5 made-up recipes to show the schema")
    ap.add_argument("--skip", nargs="*", default=[], choices=["usda", "foodon", "ontologies"])
    ap.add_argument("--out", help="report: write markdown here instead of printing")
    args = ap.parse_args()
    if args.command in ("up", "all"):
        start_neo4j(args)
    if args.command in ("load", "all"):
        cmd_load(args)
    if args.command in ("report", "all"):
        cmd_report(args)


if __name__ == "__main__":
    main()
