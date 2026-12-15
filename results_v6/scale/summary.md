# Scalability (SR Legacy pools, 8 seed-1 profiles, preferences removed)

| Pool | Solver | Foods | Compile ms (median) | Exclusions (median) | Variables (median) | Solve s (median) | Solve s (max) | proven | planned |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| n50 | highs | 50 | 0.1 | 0 | 183 | 1.2 | 1.9 | 8/8 | 8/8 |
| n50 | cpsat | 50 | 0.1 | 0 | 183 | 1.1 | 7.0 | 8/8 | 8/8 |
| n500 | highs | 500 | 0.3 | 8 | 1711 | 5.0 | 22.1 | 6/8 | 8/8 |
| n500 | cpsat | 500 | 0.3 | 8 | 1711 | 15.7 | 80.2 | 5/8 | 8/8 |
| n2000 | highs | 2000 | 0.7 | 32 | 6819 | 17.3 | 37.9 | 5/8 | 8/8 |
| n2000 | cpsat | 2000 | 0.9 | 32 | 6819 | 30.3 | 81.0 | 0/8 | 8/8 |
| all | highs | 6495 | 2.3 | 72 | 22580 | 28.6 | 58.4 | 6/8 | 8/8 |
| all | cpsat | 6495 | 2.7 | 72 | 22580 | 83.4 | 85.3 | 0/8 | 8/8 |
