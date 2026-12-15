# Back ends on one compiled model (kg_full, seed 1, 110 profiles)

| Measure | highs | cbc | cpsat | jaya |
| --- | --- | --- | --- | --- |
| profiles | 110 | 110 | 110 | 110 |
| planned, rule-feasible | 80 | 77 | 80 | 76 |
| no plan, rule-feasible | 0 | 3 | 0 | 4 |
| plans breaking a gold rule (ext) | 0 | 0 | 0 | 0 |
| energy band missed | 0 | 0 | 0 | 0 |
| flagged infeasible / expected | 30/30 | 30/30 | 30/30 | 18/30 |
| same status as HiGHS | 110 | 107 | 110 | 76 |
| same correction set as HiGHS | 30/30 | 19/30 | 21/30 | 0/30 |
| correction set = brute-force minimum | 30/30 | 30/30 | 28/30 | 0/30 |
| same adequacy Phi1 as HiGHS (1 %) | 80/80 | 76/77 | 73/80 | 19/76 |
| mean Phi1 minus HiGHS | 0.000 | 0.001 | 0.010 | 0.589 |
| all stages proven optimal | 104 | 84 | 27 | 18 |
| median solve s | 4.3 | 30.8 | 121.5 | 90.1 |
| 90th pct solve s | 68.6 | 159.6 | 212.7 | 90.4 |
| mean cost (planned, rule-feasible) | 7.33 | 7.16 | 7.28 | 10.72 |

Jaya runs one weighted objective for the whole time limit and cannot repair (no minimality certificate); its plans are scored only by the independent checker.
