# Results summary (run of 30 Nov 2026, commit after "Fix served-food link")

Benchmark v3: 336 profiles (3 seeds × 112): 258 rule-feasible (T1 30, T2 132, T3 96) and 78 infeasible
(T4 48, of which 12 carry two injected conflicts; T4-S 30). Solver: HiGHS 1.16 via PuLP 3.3.2,
1 % gap, 10 s per lexicographic stage, 3 s cost stage. Full tables: `ladder/summary.md`,
`sensitivity/summary.md`, `solvers/summary.md`, `scale/summary.md`, `pareto/frontier.csv`.

## Read this first: what is interim

1. **Quantitative gold is interim.** `data/gold/gold_quantitative.csv` is not written yet, so 198 of
   336 profiles (every condition or warfarin profile) were scored against the legacy rule table, which
   shares its sources with the KG. These numbers must be recomputed after the author writes and
   freezes the quantitative gold (`data/gold/README.md`). Exclusions are already scored externally.
2. **FoodOn exclusions agreed with the KG on every food.** On the 71-food pool the FoodOn-based exclusion
   sets equal the KG's for all eight allergy, diet and drug rules tested. This is a useful agreement
   check (the KG's hierarchy matches an external ontology), but it means the legacy and external
   tables are currently identical. A larger pool (or a second annotator for `foodon_map.csv`) is
   needed before the external gold can disagree with the KG.
3. The FoodOn mapping, the composite ingredient lists, imputed zeros and derived prices were written
   by Claude and are marked `to-verify` (see `EXPERIMENTS.md` §3b).
4. LLM baselines are built but not run (no API spend). Dry-run estimate for the full benchmark with
   3 repeats: 3,024 calls, about 5.9 M input and 1.8 M output tokens.

## Knowledge ladder (rule-feasible profiles, n = 258 per system; `fig_svr_ladder`, `fig_violation_families`)

| System | Plans breaking ≥1 gold rule, % [95 % CI] | Discordant b/c vs KG full | p (exact McNemar, Holm) | Rule F1 | Detection (336) |
|---|---|---|---|---|---|
| Nutrient table | 80.6 [75.6, 85.3] | 208/0 | <0.001 | 0.180 | 275 |
| Flat rule table | 50.8 [44.6, 57.0] | 131/0 | <0.001 | 0.610 | 305 |
| KG, no hierarchy | 38.1 [32.3, 44.4] (n = 257, 1 no plan) | 98/0 | <0.001 | 0.689 | 333 |
| KG, no applicability | 11.6 [7.8, 15.9] | 30/0 | <0.001 | 0.919 | 306 |
| KG (full) | 0.0 [0.0, 0.0] | — | — | 1.000 | 336 |
| KG strict (no repair) | 0.0 | 0/0 | 1.000 | 1.000 | 336 (flags all 78, plans none) |

- Removing the hierarchy (SUBCLASS_OF / HAS_INGREDIENT) leaves allergy (167) and diet (119) violations;
  removing applicability (only_if / except_if) leaves only condition violations (30), all in T3.
- KG full: 0 upper-limit violations, energy band met in 336/336 plans, 0 false infeasibility alarms
  (0/258). The zero is by construction for rules the KG encodes; the independent checker
  (`scripts/recheck.py`, no shared code) reproduces 0/258, 208/258 and 131/258 for KG full, nutrient
  table and flat table, agreeing on 774/774 plans.
- Cost of safety (paired Wilcoxon vs KG full, rule-feasible): mean DRI shortfall 0.5 % (KG full) vs
  0.0 % (nutrient table, p < 0.001) and 1.0 % (flat table and no-applicability, p < 0.001); mean daily
  cost 6.09 vs 4.93 (nutrient table, p = 0.10) and 6.81 (flat table, p < 0.001).
- Interim caveat applies to every condition-rule number above (point 1).

## Conflict handling (78 infeasible profiles)

| | T4 (n = 48) | T4-S (n = 30) |
|---|---|---|
| Flagged infeasible (KG full) | 48/48 | 30/30 |
| Correction set Q* is a brute-force minimum | 48/48 | 30/30 |
| Q* is a preferred minimum (patient targets relaxed before guideline rules) | 48/48 | 30/30 |
| Injected targets recovered in Q* | 30/30 | — |
| Mean \|Q*\| | 1.25 (the 12 double injections all need 2) | 1.00 |

Ablations repair worse: flat table and no-applicability return a minimum-size Q* in 87 % of T4 and
52–55 % of T4-S profiles, with larger sets (mean 1.4–1.5). These rates are measured against the
KG-full reference sets, so they partly reflect the ablations' different rule sets rather than the
repair algorithm itself. Every T4-S case found needed exactly one
relaxation, so sets of size ≥ 2 come only from the double injections. Median plan time with repair:
3.2 s.

## Objective (`fig_sensitivity`; seed 1, 76 rule-feasible profiles with preferences)

| Setting | Mean DRI shortfall % | Preferred foods used | Mean cost |
|---|---|---|---|
| Weighted, w = 0 | 0.76 | 0.43 | 6.02 |
| Weighted, w = 0.1 | 0.77 | 0.97 | 6.84 |
| Weighted, w = 0.5 | 0.99 | 1.01 | 7.67 |
| Weighted, w = 2 | 1.22 | 1.00 | 8.31 |
| Lexicographic, δ = 0 | 0.71 | 0.96 | 6.66 |
| Lexicographic, δ = 0.05 | 1.27 | 0.97 | 5.56 |
| Lexicographic, δ = 0.25 | 4.28 | 0.99 | 4.99 |

The lexicographic default keeps the lowest shortfall while using as many preferred foods as w ≥ 0.1;
in the weighted model each increase in w past 0.25 buys no further preferences and costs adequacy.
No setting produced a gold violation (0/76 each). δ trades adequacy for cost, not for preferences.

## Solvers (seed 1, 112 profiles)

HiGHS and CBC: same status 109/112 (CBC: 3 no-plan at the time limit), same correction set 26/26,
same adequacy Φ1 in 80/83 profiles where both are optimal, 0 gold violations each. Median time
1.5 s (HiGHS) vs 4.4 s (CBC). All three lexicographic stages proven optimal in 88 (HiGHS) and 84 (CBC);
the shortfall is the cost stage (median final gap 1.0 %, 90th percentile 12.6 % across the ladder).

## Scalability (`fig_scalability`; 8 seed-1 profiles, SR Legacy pools)

| Foods | Compile (median) | Plan time median (max) | Proven | Planned |
|---|---|---|---|---|
| 50 | 0.1 ms | 2.9 s (20.4 s) | 7/8 | 8/8 |
| 500 | 0.3 ms | 4.4 s (32.3 s) | 5/8 | 8/8 |
| 2,000 | 1.1 ms | 22.9 s (55.9 s) | 4/8 | 8/8 |
| 6,495 | 3.3 ms | 55.6 s (143.5 s) | 3/8 | 7/8 |

Compilation stays in milliseconds; the MILP dominates. At the full SR Legacy pool one profile found
no plan within the limits (60 s per stage), and four more stopped at the time limit with an incumbent
(3/8 proven optimal).

## Cost–adequacy frontier (`fig_pareto`; ε-constraint, 10 points)

| Profile | Cost range | Φ1 range |
|---|---|---|
| T2DM | 2.85 → 3.86 | 2.22 → 0.00 |
| Jain + CKD3 | 2.18 → 10.32 | 2.99 → 0.21 |
| HTN + CKD3 | 2.67 → 5.15 | 2.93 → 0.16 |

Jain + CKD3 never reaches full adequacy: the last 0.2 of Φ1 is not reachable at any cost in this pool.

## Bugs found and fixed during this run (disclose in the reproducibility statement if useful)

1. Foods could be "selected" (y = 1) at zero servings, collecting the preference reward without being
   eaten. Fixed with q ≥ y; all experiments were rerun from scratch afterwards.
2. Intakes were rounded to 2 decimals before checking, which turned plans at the tolerance edge into
   false violations; the checker now also allows the solver's 1e-6 feasibility tolerance.
3. The 1.00 / 1.01 tie-break between patient and guideline groups was smaller than the 1 % MIP gap;
   the cardinality stage of the repair is now solved to a zero gap.
