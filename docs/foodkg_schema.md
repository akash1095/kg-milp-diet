# FoodKG: schema, design, edges and constraints

FoodKG (Haussmann et al., ISWC 2019) as released at
[foodkg.github.io](https://github.com/foodkg/foodkg.github.io) (commit `e130bd2`), and how
`scripts/load_foodkg.py` maps it to Neo4j. Facts below come from the repo's converter code,
its ontology files, and a full parse of the released `usda.rdf`.

Live counts and properties: [foodkg_schema_report.md](foodkg_schema_report.md).

## Run and explore

```powershell
poetry run python -m pip install "pyoxigraph>=0.5"   # neo4j is already a project dependency
poetry run python scripts\load_foodkg.py all --sample-recipes --out docs\foodkg_schema_report.md
```

- Needs Docker and `usda.rdf` (manual download linked in the script; looked for in
  `data/foodkg/`, then your `Downloads` folder).
- Browser: <http://localhost:7483>, connect URL `bolt://localhost:7696`, user `neo4j`,
  password `foodkg-local` (the ports listen on this machine only).
- Optional styling: run `:style` in the query box, click **Upload GraSS styles**, choose
  `cypher/foodkg_style.grass`, click **Import**. Then paste queries from
  `cypher/foodkg_explore.cypher`.
- Container `foodkg-explore` is separate from the planner's Neo4j (7481/7694).
- A reload replaces the earlier FoodKG load. The script refuses a database holding other data.
- With Recipe1M: `... load --recipe1m <folder> --limit 5000` (`--limit 0` loads all).

## What is and is not loaded

| Layer | Source | Status |
| --- | --- | --- |
| USDA nutrients | released `usda.rdf` (4.1 M triples, 8,618 foods) | real data |
| FoodOn classes | release v2018-11-01, subtree `FOODON_00002381` (7,682 classes) | real data; the 2019 build used an Ontofox query, so the snapshot may differ |
| WhatToMake + dietary guideline ontologies | FoodKG repo `ontologies/` | real data |
| Recipes (about 1 M in the paper) | Recipe1M `layer1.json`, `det_ingrs.json` | **not available** without a sign-up; `--sample-recipes` adds 5 made-up recipes, labelled `:SyntheticSample` |

The FoodKG build page lists `foodkg-core.trig` (about 63 M triples), `foodon-links.trig`
(about 30 K) and `usda-links.trig` (about 4.1 M). The only public data download found there is
the USDA sample; the file used here holds nutrient records and no `owl:equivalentClass` links.

## Design

FoodKG is an RDF graph of nanopublications. The recipe layer and the knowledge layers meet in
one place: a shared **ingredient name** node linked by `owl:equivalentClass`.

```mermaid
flowchart LR
    R[Recipe] -->|uses| IU[IngredientUse<br/>quantity, unit, comment]
    R -->|tagged| T[Tag]
    IU -->|ing_name| IN[IngredientName]
    IN -->|owl:equivalentClass| U[USDA food]
    IN -->|owl:equivalentClass| F[FoodOn class]
    F -->|rdfs:subClassOf| F
    U -->|"sio:isAttributeOf (reversed)"| A[Attribute value + unit]
    A -->|rdf:type| N[Nutrient column class]
    N -->|rdfs:subClassOf| O[ChEBI / DBpedia / ENVO term]
```

There is **no direct edge between a USDA food and a FoodOn class**.

### IRIs (prefix `http://idea.rpi.edu/heals/kb/`)

| Entity | IRI | Consequence |
| --- | --- | --- |
| Recipe | `recipe/<sha1[:8]>-<title>` (hash of title, ingredients, tags, steps) | steps affect the IRI but are not stored as triples |
| Ingredient use | `<recipe>/ingredient/<name>` | the same name twice in a recipe merges into one node |
| Ingredient name | `ingredientname/<name>` | shared across recipes; no normalisation of plurals or synonyms |
| Tag | `tag/<name>` | shared |
| USDA link target | `usda#<NDB number>` | does not match the node IRIs in the released `usda.rdf` |

### Provenance

Each recipe is one nanopublication (head, assertion, provenance, pubInfo graphs);
`prov:wasDerivedFrom` holds the source URL. The publication id is `sha1(title)`, so recipes
with the same title share graphs. Each entity link is its own nanopublication whose only
evidence is `prov:wasGeneratedBy "linker"`: there is no score. The published build target
(`iswc`) joins Recipe1M without tags, so it produces no `tagged` edges.

### How links are made

1. USDA name = first three comma parts of the description, brackets removed, only 15 food
   groups, first occurrence wins, plus USDA common names (absent from the loader's inputs, so
   omitted there). FoodOn names = `rdfs:label`.
2. Cosine similarity between **word sets**. The best candidate is linked if it shares
   **at least one word**. There is no threshold.
3. At most one link per ingredient name per source.

On the synthetic sample this gives, for example, `salt` to FoodOn "salt water catfish (raw)"
and `honey` to USDA "Ham, honey, smoked, cooked". The loader reproduces the method and adds a
`score` property so weak links can be filtered.

The ingredient parser also rewrites quantities: when a unit follows, `12` becomes `1/2`
(meant to repair slashes lost in Recipe1M). The loader keeps this behaviour.

## Neo4j mapping

| FoodKG RDF | Neo4j | Note |
| --- | --- | --- |
| `recipe-kb:uses` | `(:Recipe)-[:USES]->(:IngredientUse)` | |
| `recipe-kb:ing_name` | `(:IngredientUse)-[:ING_NAME]->(:IngredientName)` | |
| `ing_quantity`, `ing_unit`, `ing_comment` | properties of `IngredientUse` | |
| `recipe-kb:tagged` | `(:Recipe)-[:TAGGED]->(:Tag)` | |
| `owl:equivalentClass` | `(:IngredientName)-[:EQUIVALENT_CLASS {source, score, matched_name}]->(...)` | `score` added |
| attribute node with `sio:isAttributeOf`, `sio:hasValue` | `(:USDAFood)-[:HAS_NUTRIENT {amount}]->(:Nutrient)` | reified value becomes an edge; per 100 g (USDA SR convention) |
| `sio:hasUnit` | `(:Nutrient)-[:HAS_UNIT]->(:Unit)` and `Nutrient.unit` from the column header | |
| `GmWt_n`, `GmWt_Descn` | `(:USDAFood)-[:HAS_PORTION]->(:Portion)` | |
| `rdf:type dbr:...` on a description | `(:USDAFood)-[:HAS_TYPE]->(:OntologyTerm)` | only a few dairy foods have one |
| `rdfs:subClassOf` | `SUBCLASS_OF` | |
| OWL restriction / intersection | `(:OwlClass)-[:HAS_AXIOM]->(:Axiom {expression})-[:MENTIONS]->()` | readable form |

`long_name` on `USDAFood` is added from the repo's SR Legacy 2018 CSVs (by NDB number),
because the release holds only the abbreviated names and the original linker used long ones.

## Constraints

**Core FoodKG data (recipes, USDA, links): no integrity constraints are declared.** The
converters emit no domain, range, cardinality, disjointness or SHACL shapes. What holds is
only what the build code implies (IRI merging and the linking rules above).

**Ontology axioms** (logical definitions for an OWL reasoner, not validation rules):

| Ontology | Content |
| --- | --- |
| WhatToMake | 6 defined classes: Breakfast/Lunch/Dinner/Side recipe (by meal), `LessThanOneHourRecipe` (cook time <= 60), `highGlycemicRecipe` (an ingredient with GI >= 50); `Flavor` disjoint with `Texture`; `substitutesFor` and `hasConversion` symmetric; no domain or range |
| WhatToMake individuals | 22 recipes with `hasIngredient`, 12 `substitutesFor` edges, and a few `dislikes`, `forbids`, `isAllergicTo` |
| Dietary guideline (`dgo`) | classes for guidelines, diets, patterns and users; `some`/`only` restrictions; disjoint temporal patterns; two example users (Alice, Bob) with their own restrictions |

**Numeric rules exist only as text annotations in `dgo.owl`**, so no reasoner or database
enforces them (query 17):

| Class | Rule |
| --- | --- |
| `ConsistentCarbIntakeDirective` | carbohydrate 30 to 45 g per meal, 150 g daily total (`hasPythonRepresentation`) |
| `IdealTotalFatDirective` | total fat 20 to 35% of calories (`hasPythonRepresentation`) |
| `MediterraneanDietDirective` | food tag `mediterranean` (`hasPythonRepresentation`) |
| `LowCarb`, `HighCarb`, `LowFat`, `HighProtein` | percentage ranges written as labels |

The diet classes cite a MyFitnessPal blog post as their primary source, and `LowCarb` is
labelled "45-65% of calories". Check any such value against a guideline before reusing it. Six
guideline classes (`DG..`) hold guideline-style sentences but no source link.

WhatToMake is a separate model from the core recipe schema (`wtm:hasIngredient` points straight
at an ingredient, with no quantity).

**Neo4j uniqueness constraints** (13, on `uri`, `ndb_id`, `key`, `id`) are added by the loader.

## Problems in the released `usda.rdf`

| Finding | Effect | What the loader does |
| --- | --- | --- |
| None of the 63,856 `sio:isAttributeOf` targets is a food node | nutrients cannot be joined to foods by following triples | rebuilds each food from its named graph |
| 29,294 attribute nodes are shared by several foods | merging all graphs mixes foods together | one edge per (food graph, column) |
| Vitamin D "IU" equals the microgram value for all 5,319 foods that have it | the IU column is wrong | loads it as released; use `vit_D` |
| IU columns use `UO_0000279` ("milliunits per milliliter") | wrong unit IRI | unit text taken from the column header |
| Prefix error: `CHEBI15377`, `foodon.owl03510045`, `envo.owl00002006` | IRIs do not resolve or join | repaired; original kept in `rdf_uri` |
| 37 of 46 nutrient columns have no ontology term (only `sio:Attribute`), although `sdd/usdaDM.csv` lists ChEBI ids | nutrients are hard to align | reported, not filled in |
| Double quotes are dropped from names (954 foods, inch marks) | cosmetic | kept |
| Current FoodOn has retired the root `FOODON_00002381` | a current download does not reproduce FoodKG | uses the 2018 release |

Check of the reconstruction: all 299,973 numeric values shared with the repo's conversion
input (`sdd/usda.csv`) are equal, with none missing or extra. Against SR Legacy 2018 (a newer
release), seven main nutrients agree within 1% (or 0.5 units) for 96% to 99% of foods.

## Compared with this project's KG

| Need | `kg-milp-diet` | FoodKG |
| --- | --- | --- |
| Nutrient values | `CONTAINS` | yes (`HAS_NUTRIENT`, 46 columns, 8,618 foods) |
| Food hierarchy | `IS_A`, `SUBCLASS_OF` (small, curated) | FoodOn `SUBCLASS_OF`, not connected to USDA foods |
| Allergen tree | `HAS_ALLERGEN`, `SUBCLASS_OF` | none; `isAllergicTo` only in the small WhatToMake demo |
| Clinical nutrient limits | `LIMITS`, `REQUIRES`, `ADVISES` with numbers and quotes | no edges; a few ranges as text in `dgo` |
| Drug interactions | `AVOID`, `STABLE` | none |
| Diet patterns | `FORBIDS` | `forbids` in WhatToMake only |
| Reference intakes | `DRI` | none |
| Meals | `SUITABLE_FOR`, `MealSlot` | meal and course tags in WhatToMake only |
| Substitutes | `SUBSTITUTE_FOR` | `substitutesFor`, 12 edges |
| Recipes | none | core of FoodKG |

Possible bridge: all 50 foods in `data/foods.csv` map through `fdc_id` to an SR Legacy NDB
number that exists in FoodKG.

## Other tools

Neo4j is used here because the project already runs it and its Browser draws paths and the
schema. It shows a translation of the RDF. To query the original triples with SPARQL, load
`usda.rdf` into an RDF store (the FoodKG authors use Blazegraph; GraphDB is another option),
and join nutrients to foods with `GRAPH ?g { ... }` for the reason above.
