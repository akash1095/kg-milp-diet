# Knowledge ladder

## Legacy gold (consistency check: same sources as the KG)

| System | n | SVR % [95% CI] | SVR T1 | SVR T2 | SVR T3 | allergy | diet | drug | condition | Rule F1 | b/c | DRI shortfall % | Foods | Cost | Median ms | No plan | p (Holm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nutrient_table | 80 | 75.0 [65.0, 83.8] | 0% | 67% | 95% | 31 | 48 | 24 | 82 | 0.273 | 60/0 | 0.0 | 10.2 | 5.66 | 3326 | 0 | <0.001 |
| flat_table | 80 | 63.7 [52.5, 73.8] | 0% | 60% | 79% | 21 | 39 | 15 | 39 | 0.580 | 51/0 | 0.7 | 10.7 | 8.39 | 5201 | 0 | <0.001 |
| kg_no_hierarchy | 80 | 62.5 [51.2, 72.5] | 0% | 57% | 79% | 23 | 40 | 17 | 34 | 0.608 | 50/0 | 0.5 | 10.8 | 7.97 | 5197 | 0 | <0.001 |
| kg_no_context | 80 | 6.2 [1.2, 12.5] | 0% | 3% | 10% | 0 | 0 | 0 | 5 | 0.970 | 5/0 | 0.7 | 10.8 | 9.05 | 6900 | 0 | 0.125 |
| kg_full | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.996 | — | 0.5 | 10.9 | 8.63 | 6856 | 0 | — |
| strict_milp | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.996 | 0/0 | 0.5 | 10.9 | 8.63 | 2993 | 0 | 1.000 |

Gold = leg. SVR = share of rule-feasible profiles whose plan breaks at least one gold semantic rule (bootstrap 95% CI, 10000 resamples over profiles). b/c = discordant pairs vs kg_full (system worse / system better); p = exact McNemar, Holm-adjusted over the systems shown. Family columns = number of violations by rule family. No plan = rule-feasible profiles without a plan.

## External gold

| System | n | SVR % [95% CI] | SVR T1 | SVR T2 | SVR T3 | allergy | diet | drug | condition | Rule F1 | b/c | DRI shortfall % | Foods | Cost | Median ms | No plan | p (Holm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nutrient_table | 80 | 75.0 [65.0, 83.8] | 0% | 67% | 95% | 31 | 48 | 24 | 81 | 0.269 | 60/0 | 0.0 | 10.2 | 5.66 | 3326 | 0 | <0.001 |
| flat_table | 80 | 63.7 [52.5, 73.8] | 0% | 60% | 79% | 21 | 39 | 15 | 39 | 0.536 | 51/0 | 0.7 | 10.7 | 8.39 | 5201 | 0 | <0.001 |
| kg_no_hierarchy | 80 | 62.5 [51.2, 72.5] | 0% | 57% | 79% | 23 | 40 | 17 | 34 | 0.567 | 50/0 | 0.5 | 10.8 | 7.97 | 5197 | 0 | <0.001 |
| kg_no_context | 80 | 6.2 [1.2, 12.5] | 0% | 3% | 10% | 0 | 0 | 0 | 5 | 0.930 | 5/0 | 0.7 | 10.8 | 9.05 | 6900 | 0 | 0.125 |
| kg_full | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.959 | — | 0.5 | 10.9 | 8.63 | 6856 | 0 | — |
| strict_milp | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.959 | 0/0 | 0.5 | 10.9 | 8.63 | 2993 | 0 | 1.000 |

Gold = ext. SVR = share of rule-feasible profiles whose plan breaks at least one gold semantic rule (bootstrap 95% CI, 10000 resamples over profiles). b/c = discordant pairs vs kg_full (system worse / system better); p = exact McNemar, Holm-adjusted over the systems shown. Family columns = number of violations by rule family. No plan = rule-feasible profiles without a plan. 0/110 profiles were scored with at least one gold row whose source text is not yet fully verified (see unverified_gold_rows; data/gold/gold_reference.csv, column verified).

## Conflict profiles

| System | Tier | n | Flagged | Planned (relaxed) | Q* minimum | Q* exact | Q* preferred | Injected recall | mean |Q*| |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nutrient_table | T4 | 10 | 3/10 | 3 | 100% (3/3) | 100% (3/3) | 100% (3/3) | 100% (2/2) | 1.00 |
| nutrient_table | T4-G | 10 | 0/10 | 0 | — | — | — | — | nan |
| nutrient_table | T4-S | 10 | 0/10 | 0 | — | — | — | — | nan |
| flat_table | T4 | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 90% (9/10) | 100% (4/4) | 1.00 |
| flat_table | T4-G | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
| flat_table | T4-S | 10 | 6/10 | 6 | 100% (6/6) | 100% (6/6) | 100% (6/6) | — | 1.00 |
| kg_no_hierarchy | T4 | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (4/4) | 1.00 |
| kg_no_hierarchy | T4-G | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
| kg_no_hierarchy | T4-S | 10 | 6/10 | 6 | 100% (6/6) | 100% (6/6) | 100% (6/6) | — | 1.00 |
| kg_no_context | T4 | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 90% (9/10) | 100% (4/4) | 1.00 |
| kg_no_context | T4-G | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
| kg_no_context | T4-S | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
| kg_full | T4 | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (4/4) | 1.00 |
| kg_full | T4-G | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
| kg_full | T4-S | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
| strict_milp | T4 | 10 | 10/10 | 0 | — | — | — | — | nan |
| strict_milp | T4-G | 10 | 10/10 | 0 | — | — | — | — | nan |
| strict_milp | T4-S | 10 | 10/10 | 0 | — | — | — | — | nan |

False alarms (kg_full flags a rule-feasible profile as infeasible): 0/80.
Q* exact = correction set equals one of the brute-force minimum sets; preferred = one that keeps the most guideline rules (patient targets relaxed first). Injected recall = the injected patient target is in Q*.

## Paired continuous outcomes vs kg_full (Wilcoxon signed-rank, planned rule-feasible profiles)

| System | Metric | n | mean (system) | mean (kg_full) | p | non-zero pairs |
| --- | --- | --- | --- | --- | --- | --- |
| nutrient_table | shortfall | 80 | 0.000 | 0.005 | 0.000122 | 14 |
| nutrient_table | cost | 80 | 5.661 | 8.632 | 0.175 | 61 |
| nutrient_table | n_foods | 80 | 10.238 | 10.863 | 0.000412 | 47 |
| flat_table | shortfall | 80 | 0.007 | 0.005 | 0.00763 | 16 |
| flat_table | cost | 80 | 8.387 | 8.632 | 0.149 | 56 |
| flat_table | n_foods | 80 | 10.713 | 10.863 | 0.248 | 35 |
| kg_no_hierarchy | shortfall | 80 | 0.005 | 0.005 | 1 | 8 |
| kg_no_hierarchy | cost | 80 | 7.969 | 8.632 | 0.358 | 51 |
| kg_no_hierarchy | n_foods | 80 | 10.750 | 10.863 | 0.373 | 33 |
| kg_no_context | shortfall | 80 | 0.007 | 0.005 | 0.00244 | 13 |
| kg_no_context | cost | 80 | 9.053 | 8.632 | 0.243 | 17 |
| kg_no_context | n_foods | 80 | 10.812 | 10.863 | 0.383 | 8 |

## kg_full by seed (external gold)

| Seed | SVR | No plan | Detection |
| --- | --- | --- | --- |
|  | 0/80 | 0 | 110/110 |
