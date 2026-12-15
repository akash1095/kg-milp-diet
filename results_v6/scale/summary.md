# Scalability (SR Legacy pools, 8 seed-1 profiles, preferences removed)

| Pool | Solver | Foods | Compile ms (median) | Exclusions (median) | Variables (median) | Solve s (median) | Solve s (max) | proven | planned |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| n50 | highs | 50 | 0.2 | 0 | 183 | 2.2 | 6.0 | 8/8 | 8/8 |
| n50 | cpsat | 50 | 0.1 | 0 | 183 | 6.3 | 37.6 | 6/8 | 8/8 |
| n500 | highs | 500 | 0.3 | 8 | 1711 | 5.2 | 38.5 | 6/8 | 8/8 |
| n500 | cpsat | 500 | 0.3 | 8 | 1711 | 14.7 | 80.2 | 5/8 | 8/8 |
| n2000 | highs | 2000 | 0.7 | 32 | 6819 | 23.6 | 31.0 | 4/8 | 8/8 |
| n2000 | cpsat | 2000 | 0.9 | 32 | 6819 | 28.6 | 81.1 | 0/8 | 8/8 |
| all | highs | 6495 | 2.2 | 72 | 22580 | 29.9 | 49.2 | 6/8 | 8/8 |
| all | cpsat | 6495 | 2.6 | 72 | 22580 | 47.9 | 85.5 | 0/8 | 8/8 |
