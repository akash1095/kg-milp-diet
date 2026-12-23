# Changelog

The substitute table has its own log: `CHANGELOG_substitutes.md`.

## 2026-12-15 to 2026-12-16 (v6 final run; data and code frozen for the paper)

### Fixed

- Zinc had no food data: `zinc_mg` was in `nutrients.csv` and `dri.csv` but not in `data/foods.csv` or
  `NUTRIENT_COLUMNS`, so every plan had 0 mg and a 100 % zinc shortfall (about 9 points of the reported
  DRI shortfall). Added from SR Legacy (nutrient 1095): 343 of 351 foods; 8 imputed as 0 and recorded in
  `nutrient_provenance.csv`. Also added to `scripts/build_scale_pools.py` and `scripts/import_usda.py`.
- `data/gold/foodon_closure.csv` was stale (built before 115 foods were moved to more specific FoodOn
  classes; 71 of those classes are not in the 2018 release). Rebuilt from FoodOn release 2026-09-20
  (4,234 rows). Re-scoring the v6 run changed 0 plan verdicts.
- Benchmark generator: obvious preferences (e.g. chili con carne for a vegetarian, cheeseburger for
  coeliac disease) were labelled hidden because `data/name_keywords.csv` lacked the words. 55 keyword
  rows added from the author's decisions (see `docs/HANDOFF_v6.md`, section 8).
- Benchmark generator: an allergy whose foods the diet already excludes is rejected (except the overlap
  cells); injected conflicts never target energy (the energy band is hard in the repair).
- `run_all.py rescore` failed on seedless (v6) profiles; fixed.
- Rule F1 counted the energy band as a KG rule absent from the gold; energy is now left out of F1.
- `make_tables.py`: Jaya no longer counted as proven; frontier macros use the v6 profiles and only
  non-dominated points; new `tab_solvers_proof.tex` and per-stage proof macros.
- `make_figures.py`: figures are also written to `paper/kbs_draft/figures/` (the paper showed v5 figures).

### Added

- Proof per lexicographic stage (`proven1`-`proven3`) in all result files.
- `tests/test_nutrient_data.py`: every nutrient with a DRI target has a food column, is loaded and
  has provenance.

### Removed

- `name_filter` baseline from the experiments (decision D8 reversed).

### Changed

- `profiles/v6` regenerated (seed 6) and approved by the author on 16 Dec 2026.
- `profiles/v6_frontier`: `v6_056_T3` replaced by `v6_052_T3` (vegan, osteoporosis, woman 66).
- v6 run of 16 Dec 2026 (commit `60f66d2`) is the paper's result set; see `paper/kbs_draft/findings_v6.md`.

### Known issues (reported as limitations; not fixed)

- Gold gaps listed in `data/gold/README.md` (Known gaps): baseline violation rates are lower bounds.
- `scripts/recheck.py` is v5 only; the independent recheck is not part of the paper.
- When a later stage returns no plan, the earlier stages' proof flags are dropped; the CP-SAT status is
  not saved.

## 2026-12-14 (not yet committed)

### Added

- `tests/test_drug_rules.py`: for each of the 30 drugs, checks that the excluded foods match the gold
  reference, that every advice statement is reported, and that advice changes no nutrient limit, goal
  or preference.
- `data/foods_ppnap_2017_2018_final.csv`: food prices from USDA ERS Purchase to Plate National Average
  Prices (PP-NAP 2017/2018), reviewed by the author. **To be renamed to `data/foods.csv`.**
  - All 351 raw prices and descriptions match the official USDA file.
  - Foods, order and nutrient values are the same as in `data/foods.csv`.
  - 145 prices were imputed by USDA itself; 23 raw foods are priced from a cooked item.
- `docs/HANDOFF_v6.md`: state, decisions and next steps for the v6 work.
- `paper/kbs_draft/tools/check_numbers.py` and `number_constants.txt`: find numbers typed into the text.

- `scripts/check_nutrients.py`: compares every nutrient value in `data/foods.csv` with USDA SR Legacy
  and changes nothing. On 14 December 2026: 351 foods, 4914 values, no failures (values that USDA does
  not report pass if recorded as imputed).

### Removed

- `scripts/build_composites.py`, `add_mixed_dishes.py`, `merge_staged_foods.py`, `propose_foods.py`:
  one-off scripts whose output is now edited by hand. Running them again would overwrite that work.
  They remain in the git history.

### Changed

- `data/foodon_map.csv` and `data/gold/foodon_rules.csv`: reviewed and edited by the author.
  `data/gold/foodon_closure.csv` is **not yet rebuilt** from them.
- `EXPERIMENTS.md`: the removed build step is replaced by the nutrient check.
- `data/gold/updated_gold_reference.csv`: `CIP-Dairy` (was `exclude`) and `ORL-Fat` (was `max`) are now
  `advice`. **To be renamed to `data/gold/gold_reference.csv`.**

### Fixed

- Drug advice about foods or dairy (12 of 44 statements) was stored in the graph but never reported.
  Changed `src/kgdiet/kg.py`, `src/kgdiet/neo4j_kg.py` and `cypher/templates.cypher`. Plans are not
  affected. The Neo4j change is not tested against a server.

### Decisions

- Cost stays in the third objective, using the PP-NAP prices. The choice of frontier figure is open.

### Known issues

- On the laptop, the CBC repair test hangs (with old and new prices), and the two CP-SAT tests fail
  because `ortools` is not installed. Other tests: 80 passed, 18 skipped.
- The v6 results from the second machine are not yet checked, and they predate the changes above.
- Until the closure is rebuilt, the reference excludes nothing for a crab allergy.
- Soy sauce and dishes made with it (coeliac), breaded foods and ice cream sandwiches (wheat) are
  excluded by neither the system nor the reference. The egg tag of the reduced-fat mayonnaise is to be
  checked.
- The ingredient lists in `data/food_ingredients.csv` are not yet verified.
