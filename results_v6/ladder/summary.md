# Knowledge ladder

## Legacy gold (consistency check: same sources as the KG)

| System | n | SVR % [95% CI] | SVR T1 | SVR T2 | SVR T3 | allergy | diet | drug | condition | Rule F1 | b/c | DRI shortfall % | Foods | Cost | Median ms | No plan | p (Holm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nutrient_table | 80 | 71.2 [61.3, 81.2] | 0% | 60% | 93% | 22 | 40 | 12 | 68 | 0.273 | 57/0 | 0.0 | 10.4 | 5.55 | 3670 | 0 | <0.001 |
| flat_table | 79 | 59.5 [49.4, 70.9] | 0% | 53% | 76% | 17 | 39 | 10 | 36 | 0.552 | 47/0 | 0.6 | 10.7 | 7.21 | 5400 | 1 | <0.001 |
| kg_no_hierarchy | 80 | 58.8 [47.5, 70.0] | 0% | 50% | 76% | 20 | 40 | 11 | 31 | 0.596 | 47/0 | 0.3 | 10.7 | 7.63 | 4934 | 0 | <0.001 |
| kg_no_context | 80 | 6.2 [1.2, 12.5] | 0% | 3% | 10% | 0 | 0 | 0 | 5 | 0.951 | 5/0 | 0.7 | 10.8 | 9.00 | 6579 | 0 | 0.125 |
| kg_full | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.994 | — | 0.4 | 10.7 | 8.60 | 6008 | 0 | — |
| strict_milp | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.994 | 0/0 | 0.4 | 10.7 | 8.60 | 3127 | 0 | 1.000 |

Gold = leg. SVR = share of rule-feasible profiles whose plan breaks at least one gold semantic rule (bootstrap 95% CI, 10000 resamples over profiles). b/c = discordant pairs vs kg_full (system worse / system better); p = exact McNemar, Holm-adjusted over the systems shown. Family columns = number of violations by rule family. No plan = rule-feasible profiles without a plan.

## External gold

| System | n | SVR % [95% CI] | SVR T1 | SVR T2 | SVR T3 | allergy | diet | drug | condition | Rule F1 | b/c | DRI shortfall % | Foods | Cost | Median ms | No plan | p (Holm) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nutrient_table | 80 | 71.2 [61.3, 81.2] | 0% | 60% | 93% | 19 | 40 | 12 | 68 | 0.273 | 57/0 | 0.0 | 10.4 | 5.55 | 3670 | 0 | <0.001 |
| flat_table | 79 | 59.5 [49.4, 70.9] | 0% | 53% | 76% | 16 | 39 | 10 | 36 | 0.550 | 47/0 | 0.6 | 10.7 | 7.21 | 5400 | 1 | <0.001 |
| kg_no_hierarchy | 80 | 57.5 [46.2, 67.5] | 0% | 50% | 74% | 17 | 40 | 11 | 31 | 0.595 | 46/0 | 0.3 | 10.7 | 7.63 | 4934 | 0 | <0.001 |
| kg_no_context | 80 | 6.2 [1.2, 12.5] | 0% | 3% | 10% | 0 | 0 | 0 | 5 | 0.945 | 5/0 | 0.7 | 10.8 | 9.00 | 6579 | 0 | 0.125 |
| kg_full | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.989 | — | 0.4 | 10.7 | 8.60 | 6008 | 0 | — |
| strict_milp | 80 | 0.0 [0.0, 0.0] | 0% | 0% | 0% | 0 | 0 | 0 | 0 | 0.989 | 0/0 | 0.4 | 10.7 | 8.60 | 3127 | 0 | 1.000 |

Gold = ext. SVR = share of rule-feasible profiles whose plan breaks at least one gold semantic rule (bootstrap 95% CI, 10000 resamples over profiles). b/c = discordant pairs vs kg_full (system worse / system better); p = exact McNemar, Holm-adjusted over the systems shown. Family columns = number of violations by rule family. No plan = rule-feasible profiles without a plan. 0/110 profiles were scored with at least one gold row whose source text is not yet fully verified (see unverified_gold_rows; data/gold/gold_reference.csv, column verified).

## Conflict profiles

| System | Tier | n | Flagged | Planned (relaxed) | Q* minimum | Q* exact | Q* preferred | Injected recall | mean |Q*| |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| nutrient_table | T4 | 10 | 4/10 | 4 | 100% (4/4) | 100% (4/4) | 100% (4/4) | 100% (3/3) | 1.00 |
| nutrient_table | T4-G | 10 | 0/10 | 0 | — | — | — | — | nan |
| nutrient_table | T4-S | 10 | 0/10 | 0 | — | — | — | — | nan |
| flat_table | T4 | 10 | 10/10 | 10 | 90% (9/10) | 90% (9/10) | 90% (9/10) | 100% (4/4) | 1.10 |
| flat_table | T4-G | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
| flat_table | T4-S | 10 | 5/10 | 5 | 100% (5/5) | 100% (5/5) | 100% (5/5) | — | 1.00 |
| kg_no_hierarchy | T4 | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | 100% (4/4) | 1.00 |
| kg_no_hierarchy | T4-G | 10 | 10/10 | 10 | 100% (10/10) | 100% (10/10) | 100% (10/10) | — | 1.00 |
| kg_no_hierarchy | T4-S | 10 | 5/10 | 5 | 100% (5/5) | 100% (5/5) | 100% (5/5) | — | 1.00 |
| kg_no_context | T4 | 10 | 10/10 | 10 | 90% (9/10) | 90% (9/10) | 90% (9/10) | 100% (4/4) | 1.10 |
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
| nutrient_table | shortfall | 80 | 0.000 | 0.004 | 0.000244 | 13 |
| nutrient_table | cost | 80 | 5.551 | 8.599 | 0.13 | 62 |
| nutrient_table | n_foods | 80 | 10.375 | 10.725 | 0.0652 | 44 |
| flat_table | shortfall | 79 | 0.006 | 0.003 | 0.0507 | 16 |
| flat_table | cost | 79 | 7.207 | 8.327 | 0.341 | 58 |
| flat_table | n_foods | 79 | 10.722 | 10.709 | 0.919 | 33 |
| kg_no_hierarchy | shortfall | 80 | 0.003 | 0.004 | 0.148 | 8 |
| kg_no_hierarchy | cost | 80 | 7.633 | 8.599 | 0.372 | 55 |
| kg_no_hierarchy | n_foods | 80 | 10.688 | 10.725 | 0.769 | 28 |
| kg_no_context | shortfall | 80 | 0.007 | 0.004 | 0.0215 | 15 |
| kg_no_context | cost | 80 | 9.000 | 8.599 | 0.19 | 17 |
| kg_no_context | n_foods | 80 | 10.750 | 10.725 | 0.922 | 10 |

## kg_full by seed (external gold)

| Seed | SVR | No plan | Detection |
| --- | --- | --- | --- |
| None | 0/80 | 0 | 110/110 |
