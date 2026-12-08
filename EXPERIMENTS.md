# Experiments: how to reproduce, and what is open

Branch `method-experiment`, 7 Dec 2026. All commands run from the repository root with
`PYTHONPATH=src` and `KGDIET_BACKEND=memory` (the in-memory KG; the Neo4j backend answers the same
named queries from `cypher/templates.cypher`).

```
pip install "pulp>=2.8,<3" highspy ortools scipy matplotlib rdflib pytest
python -m pytest -q tests/            # 49 tests; the Neo4j parity tests skip without a server
```

PuLP 2.x bundles the CBC binary; PuLP 3+ no longer does, so `--solver cbc` needs PuLP < 3.

## 0. What changed on this branch

| Area | Change |
|---|---|
| Model | `q_f <= U_f * y_f` restored next to `q_f >= y_f` (food-count limit was ignored). |
| Solver-neutral model | `src/kgdiet/lp.py` (variables, rows, groups); `src/kgdiet/backends.py` (HiGHS, CBC via PuLP; CP-SAT with conservative integer scaling; Jaya heuristic). The lexicographic and repair drivers in `model.py` contain no solver code. |
| Knowledge | New conditions: dyslipidaemia, coeliac disease (condition `FORBIDS` gluten_cereal), osteoporosis (calcium floor `per_rda`), heart failure and gout (advice only). Vitamin D added (all foods, DRI). Sodium 2300 mg everywhere (1500 mg as advice). Diabetes + CKD protein: 0.6-0.8 g/kg hard, 0.8 g/kg ADA target as a soft goal (`TARGETS`). Warfarin: advice only. Rules carry a `statement_id`; repair relaxes statements. |
| Foods | F56 barley, F57 rye bread, F58 couscous; composites C17-C19 (barley soups, rye crackers with cheese); F04/F06 moved to `wheat_product`. |
| Gold | `data/gold/gold_reference.csv`: one row per source statement, combined by a fixed procedure in `verify.py` (general -> disease -> combination overrides -> strictest; advice and equal-rank disagreements recorded, not enforced). FoodOn exclusions add coeliac disease. |
| Benchmark | `profiles/v4` (3 seeds x 133 profiles). |
| Removed | Everything LLM-related from the earlier pipeline (not ported). `src/kgdiet/llm.py` (parse, explain) is unchanged and not used by the experiments. |

## 1. Data build (already done; rerun only after changing the inputs)

```
python scripts/build_composites.py          # foods.csv, food_ingredients.csv, foodon_map.csv, vitamin D
python scripts/build_foodon_closure.py      # data/gold/foodon_closure.csv (needs rdflib and data/foodkg/foodon_2018-11-01.owl)
python scripts/build_scale_pools.py         # data_scale/{n50,n500,n2000,all} (not tracked by git)
python scripts/make_benchmark.py --out profiles/v4 --seeds 1 2 3
```

## 2. Experiments

```
python scripts/run_all.py ladder --jobs 2        # 6 systems x 399 profiles
python scripts/run_all.py solvers --jobs 2       # kg_full on seed 1: highs, cbc, cpsat, jaya
python scripts/run_all.py sensitivity --jobs 2   # weighted w in {0,.1,.25,.5,1,2}; lex delta in {0,.05,.25}
python scripts/run_all.py pareto                 # epsilon-constraint cost vs adequacy, 3 profiles
python scripts/run_all.py scale                  # SR Legacy pools 50/500/2000/6495, HiGHS and CP-SAT
python scripts/recheck.py                        # independent re-check (no kgdiet import)
python scripts/make_figures.py                   # results/figures/*.pdf|png
```

Outputs go to `results/<part>/` (`runs.csv` + `summary.md`). System names in code and paper:
`kg_no_hierarchy` = "KG, no closure"; `kg_no_context` = "KG, no conditions"; `strict_milp` = "strict".

## 3. Open items for the author

1. **Gold reference** (`data/gold/gold_reference.csv`): every row has a `verified` status; none is
   `yes` yet. Check each quote against the full text (flags: potassium 3500 mg is the 2017 number;
   saturated fat 6 % comes from the 2013 lifestyle guideline because the 2026 dyslipidaemia guideline
   gives no number; KDOQI uses ideal body weight, the model uses actual weight; osteoporosis calcium
   numbers partly confirmed; ADA section 11 recommendation number from the 2025 text). Then set
   `verified=yes`, commit and tag (e.g. `gold-v1`) and rerun section 2.
2. **Files written by Claude, to verify**: `data/food_ingredients.csv` (ingredients of C01-C19),
   `data/foodon_map.csv` and `data/gold/foodon_rules.csv`, imputed zeros and derived prices in
   `data/foods.csv` (see `nutrient_provenance.csv`), the Jain definition (secondary source; honey and
   mushrooms not modelled), the phenelzine label section.
3. **Neo4j**: new queries (`q_condition_forbidden_foods`, `q_drug_advice`, `TARGETS` in
   `q_condition_rules`) were added to `cypher/templates.cypher` and `neo4j_kg.py` but not run against
   a live server. Run `kgdiet neo4j-load` and `pytest tests/test_neo4j_backend.py`.
