# Knowledge ladder

## Legacy gold (consistency check: same sources as the KG)

| System | n | SVR % [95% CI] | SVR T1 | SVR T2 | SVR T3 | allergy | diet | drug | condition | Rule F1 | b/c | DRI shortfall % | Foods | Cost | Median ms | No plan | p (Holm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nutrient_table | 80 | 75.0 [65.0, 83.8] | 0% | 67% | 95% | 30 | 48 | 23 | 81 | 0.273 | 60/0 | 9.1 | 10.4 | 5.66 | 3295 | 0 | <0.001 |
| flat_table | 80 | 68.8 [58.8, 78.8] | 0% | 60% | 88% | 25 | 39 | 17 | 39 | 0.580 | 55/0 | 9.8 | 10.7 | 6.90 | 5040 | 0 | <0.001 |
| kg_no_hierarchy | 80 | 67.5 [57.5, 77.5] | 0% | 57% | 88% | 27 | 41 | 19 | 34 | 0.608 | 54/0 | 9.6 | 10.8 | 6.68 | 4450 | 0 | <0.001 |
| kg_no_context | 80 | 6.2 [1.2, 12.5] | 0% | 3% | 10% | 0 | 0 | 0 | 5 | 0.970 | 5/0 | 9.8 | 10.8 | 7.59 | 4824 | 0 | 0.125 |
| name_filter | 80 | 58.8 [47.5, 68.8] | 0% | 57% | 71% | 24 | 17 | 16 | 20 | 0.898 | 47/0 | 9.6 | 10.9 | 8.93 | 4136 | 0 | <0.001 |
| kg_full | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.996 | — | 9.6 | 10.8 | 7.33 | 4608 | 0 | — |
| strict_milp | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.996 | 0/0 | 9.6 | 10.8 | 7.33 | 3050 | 0 | 1.000 |

Gold = leg. SVR = share of rule-feasible profiles whose plan breaks at least one gold semantic rule (bootstrap 95% CI, 10000 resamples over profiles). b/c = discordant pairs vs kg_full (system worse / system better); p = exact McNemar, Holm-adjusted over the systems shown. Family columns = number of violations by rule family. No plan = rule-feasible profiles without a plan.

## External gold

| System | n | SVR % [95% CI] | SVR T1 | SVR T2 | SVR T3 | allergy | diet | drug | condition | Rule F1 | b/c | DRI shortfall % | Foods | Cost | Median ms | No plan | p (Holm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nutrient_table | 80 | 75.0 [65.0, 83.8] | 0% | 67% | 95% | 30 | 48 | 23 | 80 | 0.269 | 60/0 | 9.1 | 10.4 | 5.66 | 3295 | 0 | <0.001 |
| flat_table | 80 | 68.8 [58.8, 78.8] | 0% | 60% | 88% | 25 | 39 | 17 | 39 | 0.536 | 55/0 | 9.8 | 10.7 | 6.90 | 5040 | 0 | <0.001 |
| kg_no_hierarchy | 80 | 67.5 [57.5, 77.5] | 0% | 57% | 88% | 27 | 41 | 19 | 34 | 0.567 | 54/0 | 9.6 | 10.8 | 6.68 | 4450 | 0 | <0.001 |
| kg_no_context | 80 | 6.2 [1.2, 12.5] | 0% | 3% | 10% | 0 | 0 | 0 | 5 | 0.930 | 5/0 | 9.8 | 10.8 | 7.59 | 4824 | 0 | 0.125 |
| name_filter | 80 | 58.8 [47.5, 68.8] | 0% | 57% | 71% | 24 | 17 | 16 | 20 | 0.861 | 47/0 | 9.6 | 10.9 | 8.93 | 4136 | 0 | <0.001 |
| kg_full | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.959 | — | 9.6 | 10.8 | 7.33 | 4608 | 0 | — |
| strict_milp | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.959 | 0/0 | 9.6 | 10.8 | 7.33 | 3050 | 0 | 1.000 |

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
| name_filter | T4 | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (4/4) | 1.00 |
| name_filter | T4-G | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
| name_filter | T4-S | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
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
| nutrient_table | shortfall | 80 | 0.091 | 0.096 | 0.000122 | 14 |
| nutrient_table | cost | 80 | 5.660 | 7.325 | 0.84 | 60 |
| nutrient_table | n_foods | 80 | 10.363 | 10.775 | 0.0145 | 45 |
| flat_table | shortfall | 80 | 0.098 | 0.096 | 0.119 | 18 |
| flat_table | cost | 80 | 6.902 | 7.325 | 0.0826 | 57 |
| flat_table | n_foods | 80 | 10.713 | 10.775 | 0.733 | 36 |
| kg_no_hierarchy | shortfall | 80 | 0.096 | 0.096 | 0.102 | 11 |
| kg_no_hierarchy | cost | 80 | 6.681 | 7.325 | 0.106 | 54 |
| kg_no_hierarchy | n_foods | 80 | 10.750 | 10.775 | 0.908 | 32 |
| kg_no_context | shortfall | 80 | 0.098 | 0.096 | 0.0256 | 15 |
| kg_no_context | cost | 80 | 7.593 | 7.325 | 0.442 | 18 |
| kg_no_context | n_foods | 80 | 10.825 | 10.775 | 0.383 | 8 |

## kg_full by seed (external gold)

| Seed | SVR | No plan | Detection |
| --- | --- | --- | --- |
|  | 0/80 | 0 | 110/110 |
