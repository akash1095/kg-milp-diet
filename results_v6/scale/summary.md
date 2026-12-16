# Scalability (SR Legacy pools, 8 seed-1 profiles, preferences removed)

| Pool | Solver | Foods | Compile ms (median) | Exclusions (median) | Variables (median) | Solve s (median) | Solve s (max) | proven | planned |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| n50 | highs | 50 | 0.1 | 1 | 183 | 2.0 | 3.5 | 8/8 | 8/8 |
| n50 | cpsat | 50 | 0.1 | 1 | 183 | 4.0 | 37.3 | 6/8 | 8/8 |
| n500 | highs | 500 | 0.3 | 12 | 1683 | 5.6 | 38.1 | 6/8 | 8/8 |
| n500 | cpsat | 500 | 0.2 | 12 | 1683 | 20.8 | 80.2 | 4/8 | 8/8 |
| n2000 | highs | 2000 | 0.7 | 45 | 6714 | 23.3 | 33.4 | 4/8 | 8/8 |
| n2000 | cpsat | 2000 | 0.8 | 45 | 6714 | 29.1 | 81.0 | 0/8 | 8/8 |
| all | highs | 6495 | 2.4 | 72 | 22373 | 29.5 | 48.6 | 6/8 | 8/8 |
| all | cpsat | 6495 | 2.3 | 72 | 22373 | 79.1 | 85.3 | 0/8 | 8/8 |
