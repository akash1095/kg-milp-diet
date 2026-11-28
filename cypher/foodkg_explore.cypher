// Queries for exploring FoodKG in the Neo4j Browser (http://localhost:7483).
// Load first: python scripts/load_foodkg.py all --sample-recipes
// Styling: run :style, click "Upload GraSS styles", pick cypher/foodkg_style.grass, click Import.
// Then paste one query at a time.
// Recipe queries (7-10) return rows only if a recipe layer is loaded.

// 1. Schema picture: which labels connect through which relationship types
CALL db.schema.visualization();

// 2. Counts per label and per relationship type
MATCH (n) WHERE NOT n:FoodKGMeta RETURN labels(n) AS labels, count(*) AS nodes ORDER BY nodes DESC;
MATCH ()-[r]->() RETURN type(r) AS relationship, count(*) AS edges ORDER BY edges DESC;

// 3. Constraints and indexes (all added by the loader)
SHOW CONSTRAINTS;
SHOW INDEXES;

// 4. One USDA food: its nutrients as a table (per 100 g)
MATCH (f:USDAFood {ndb_id: '01001'})-[h:HAS_NUTRIENT]->(n:Nutrient)
RETURN f.name AS food, n.label AS nutrient, h.amount AS amount, n.unit AS unit ORDER BY n.position;

// 5. The same food as a picture: nutrients, portions, units and ontology terms
MATCH (f:USDAFood {ndb_id: '01001'})
OPTIONAL MATCH p1 = (f)-[:HAS_NUTRIENT]->(n:Nutrient)-[:HAS_UNIT|SUBCLASS_OF]->()
OPTIONAL MATCH p2 = (f)-[:HAS_PORTION|HAS_TYPE]->()
RETURN f, p1, p2;

// 6. FoodOn: the top two levels of the class tree
MATCH p = (:FoodOnClass)-[:SUBCLASS_OF*1..2]->(:FoodOnClass {curie: 'obo:FOODON_00002381'})
RETURN p LIMIT 150;

// 7. Core FoodKG shape: recipe -> ingredient use -> ingredient name, and tags
MATCH p = (r:Recipe)-[:USES]->(:IngredientUse)-[:ING_NAME]->(:IngredientName)
WITH r, collect(p) AS paths LIMIT 3
OPTIONAL MATCH t = (r)-[:TAGGED]->(:Tag)
RETURN paths, collect(t);

// 8. Full path from a recipe to nutrients. Note it goes through a fuzzy name link.
MATCH (r:Recipe)-[:USES]->(u:IngredientUse)-[:ING_NAME]->(i:IngredientName)-[e:EQUIVALENT_CLASS {source: 'usda'}]->(f:USDAFood)
MATCH (f)-[h:HAS_NUTRIENT]->(n:Nutrient {key: 'sodium'})
RETURN r.title AS recipe, u.quantity AS qty, u.unit AS unit, i.name AS ingredient,
       coalesce(f.long_name, f.name) AS matched_food, e.score AS match_score, h.amount AS sodium_mg_per_100g
ORDER BY recipe, ingredient;

// 9. Link quality: weakest entity links first
MATCH (i:IngredientName)-[e:EQUIVALENT_CLASS]->(t)
RETURN i.name AS ingredient, e.source AS source, e.score AS score,
       coalesce(t.long_name, t.name, t.label) AS target
ORDER BY score, ingredient LIMIT 50;

// 10. One ingredient name with both of its links and the FoodOn ancestors
MATCH (i:IngredientName {name: 'peanut butter'})-[:EQUIVALENT_CLASS]->(t)
OPTIONAL MATCH p = (t:FoodOnClass)-[:SUBCLASS_OF*]->(:FoodOnClass {curie: 'obo:FOODON_00002381'})
RETURN i, t, p;

// 11. Full-text search (also: 'foodon_text', 'ingredient_text')
CALL db.index.fulltext.queryNodes('usda_text', 'cheddar AND cheese') YIELD node, score
RETURN node.ndb_id AS ndb_id, coalesce(node.long_name, node.name) AS food, score LIMIT 20;

// 12. OWL constraints: every class axiom in readable form
MATCH (c:OwlClass)-[:HAS_AXIOM]->(a:Axiom)
RETURN c.curie AS class, a.kind AS kind, a.expression AS expression ORDER BY class;

// 13. OWL constraints as a picture (WhatToMake recipe classes)
MATCH p = (c:OwlClass)-[:HAS_AXIOM]->(:Axiom)-[:MENTIONS]->()
WHERE c.curie STARTS WITH 'wtm:'
RETURN p;

// 14. Dietary guideline ontology (class hierarchy, axioms, disjointness)
MATCH p = (a:OwlClass)-[:SUBCLASS_OF|DISJOINT_WITH|EQUIVALENT_TO]->(:OwlClass)
WHERE a.curie STARTS WITH 'dgo:'
RETURN p;

// 15. User-facing edges in WhatToMake: substitutes, allergies, dislikes, forbids
MATCH p = (:Individual)-[:SUBSTITUTES_FOR|IS_ALLERGIC_TO|DISLIKES|FORBIDS]->(:Individual)
RETURN p;

// 16. Apply an OWL definition by hand: high-glycemic recipes (any ingredient with GI >= 50)
MATCH (r:Individual)-[:HAS_INGREDIENT]->(i:Individual) WHERE i.hasGlycemicIndex >= 50
RETURN r.label AS recipe, collect(i.label + ' (' + i.hasGlycemicIndex + ')') AS high_gi_ingredients;

// 17. Numeric guideline rules, stored as annotations (not as OWL logic)
MATCH (c:OwlClass) WHERE c.python_rule IS NOT NULL OR c.source IS NOT NULL
RETURN c.curie AS class, c.label AS label, c.python_rule AS rule, c.source AS source ORDER BY class;

// 18. Data check: nutrient columns that lost their ontology mapping in the release
MATCH (n:Nutrient) WHERE NOT (n)-[:SUBCLASS_OF]->(:OntologyTerm)
RETURN n.key AS nutrient, n.label AS column_label ORDER BY n.position;

// 19. Data check: vitamin D "IU" values duplicate the microgram values
MATCH (n1:Nutrient {key: 'vit_D'})<-[a:HAS_NUTRIENT]-(f:USDAFood)-[b:HAS_NUTRIENT]->(n2:Nutrient {key: 'vit_D_IU'})
WHERE a.amount > 0
RETURN f.name AS food, a.amount AS vit_d_ug, b.amount AS vit_d_iu_as_released LIMIT 15;
