# Changelog

The substitute table has its own log: `CHANGELOG_substitutes.md`.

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
