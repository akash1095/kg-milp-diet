# Back ends on one compiled model (kg_full, seed 1, 110 profiles)

| Measure | highs | cbc | cpsat | jaya |
| --- | --- | --- | --- | --- |
| profiles | 110 | 110 | 110 | 110 |
| planned, rule-feasible | 80 | 75 | 78 | 76 |
| no plan, rule-feasible | 0 | 5 | 2 | 4 |
| plans breaking a gold rule (ext) | 0 | 0 | 0 | 0 |
| energy band missed | 0 | 0 | 0 | 0 |
| flagged infeasible / expected | 30/30 | 30/30 | 30/30 | 18/30 |
| same status as HiGHS | 110 | 105 | 108 | 76 |
| same correction set as HiGHS | 30/30 | 18/30 | 17/30 | 0/30 |
| correction set = brute-force minimum | 30/30 | 30/30 | 29/30 | 0/30 |
| same adequacy Phi1 as HiGHS (1 %) | 80/80 | 73/75 | 75/78 | 16/76 |
| mean Phi1 minus HiGHS | 0.000 | 0.000 | 0.012 | 0.600 |
| all stages proven optimal | 85 | 67 | 34 | 18 |
| median solve s | 6.9 | 71.3 | 121.6 | 90.1 |
| 90th pct solve s | 121.8 | 180.2 | 213.0 | 90.1 |
| mean cost (planned, rule-feasible) | 8.63 | 7.82 | 8.49 | 11.01 |

Jaya runs one weighted objective for the whole time limit and cannot repair (no minimality certificate); its plans are scored only by the independent checker.
