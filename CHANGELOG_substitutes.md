# Changelog: substitute table (`data/substitutes.csv`)

## 2026-12-12: hand-written pairs replaced by a computed similarity

**Before.** 17 hand-picked rows (`food_id, substitute_id, similarity`) for the first ~50 foods; the
similarity values (0.4 to 0.8) were subjective. Nothing was derived from the data, and the 300-food
curated list had no coverage.

**Now.** `scripts/build_substitutes.py` rebuilds the file deterministically from `foods.csv`,
`food_classes.csv`, `allergens.csv` and `food_ingredients.csv`. Output format is unchanged, so
`kg.py`, `compiler.py` (rule M12) and the Neo4j loader need no change.
Run: `python scripts/build_substitutes.py [--k 3] [--min-sim 0.5] [--dry-run]`.
Result: 853 edges covering 291 of 300 foods (top 3 per food, similarity >= 0.5).

## Method (text to move into LaTeX, Section 4 / appendix)

For an excluded food *f* and a candidate *g*, the similarity is a convex combination of four terms:

    sim(f,g) = 0.50 * S_nut + 0.30 * S_cls + 0.10 * S_slot + 0.10 * S_serv

| Term | Definition | Why |
|---|---|---|
| S_nut | `exp(-d)`; d is the weighted RMS distance between z-scored `log1p` per-100 g values of 14 nutrients (energy, protein, carbohydrate, fat, saturated fat, fibre, sugar, sodium, potassium, phosphorus, calcium, iron, vitamin K, vitamin D). Energy, protein, carbohydrate and fat have weight 2, the others 1. | A substitute should keep the nutrient profile that the plan relies on. `log1p` limits the effect of the large range of micronutrients; z-scoring over the food pool puts all nutrients on one scale. |
| S_cls | Wu-Palmer similarity in the food-class tree: `2*depth(LCA) / (depth(f)+depth(g))`, root depth 1. | Keeps a swap inside a food category (nut for seed, fish for fish) and ranks cross-category swaps lower. |
| S_slot | Jaccard overlap of the meal slots (B, L, D, S). | A breakfast food should not replace a dinner-only food. |
| S_serv | `min/max` of energy per serving. | Plans use whole servings, so a swap should not change the energy of a serving by a large factor. |

**Hard filters (a candidate is dropped, not down-weighted).**
1. `g = f`.
2. Allergen overlap: the allergen tags of *f* and *g*, each expanded to all ancestors in the allergen
   hierarchy, must be disjoint. Composite foods take the union of the tags of their ingredients (they carry no
   tags of their own). A substitute therefore never carries the allergen that caused the exclusion.
3. A composite (`mixed_dish`) is paired only with a composite.
4. No shared meal slot.
5. *f* and *g* are linked by `HAS_INGREDIENT`.

**Selection.** Per food, keep the top K = 3 candidates with similarity >= 0.5, rounded to two decimals.
Ties are broken by food id. The compiler uses the highest-similarity substitute that is not itself
excluded, so K > 1 gives fall-backs.

## Notes and limits (for the Limitations paragraph)
- The weights (0.50/0.30/0.10/0.10), K and the 0.5 threshold are design choices and have not been tuned or
  validated against expert judgement. A sensitivity check on the weights is open.
- Similarity is symmetric in definition, but edges are stored per excluded food, so the table is not.
- Cross-category matches occur when the class tree has no close neighbour (for example egg to canned tuna,
  salmon to shellfish). They are admissible but low-ranked; a dietitian should review them.
- Foods are filtered by the recorded allergen tags only. Cross-reactivity not in the allergen hierarchy
  (for example peanut and tree nut) is not modelled.
- 9 foods have no substitute: dairy items whose neighbours all carry the milk tag (F39, F41, F54, C06, G003,
  G011, G024, G027) and dried egg (G031).
- The scaled benchmark pools (`build_scale_pools.py`) still write an empty substitute table (header only).

## Tests
`test_cq13_substitutes` and `test_substitute_for_excluded_preference` expect almonds (F14) to map first to
sunflower seeds (F17). The new table keeps that result (F14 -> F17, 0.78).
