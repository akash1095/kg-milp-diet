# Findings memo: v6 run (written 15 Dec 2026, from the result files only)

Run: `results_v6/` (second machine, 15 Dec 08:47-11:39). Ladder, solvers, sensitivity, scale: exit 0,
ALL DONE. Pareto: **not in this run**. Profiles: commit `9967361` (110; matched by preferred foods
in the plans, 147/346 vs 28/350 for the earlier set). Gold: `gold_reference.csv`, 44 rows. Code
commit at run time: not recorded. Limits: 90 s per stage, 120 s for stage 3, 1 thread; "proven" =
within a 1 % relative gap.

**Verdict: dry run, not the paper's numbers.** One data defect changes every adequacy number, and
claim 4 is not supported as worded. The safety and conflict results are strong.

## What held
- Claim 1 (knowledge does the work). Share of rule-feasible profiles (n = 80) whose plan breaks a
  gold rule: nutrient_table 75.0 %, flat_table 68.8 %, kg_no_hierarchy 67.5 %, name_filter 58.8 %,
  kg_no_context 6.2 %, kg_full 0 %. Holm-adjusted McNemar p < 0.001 for the first four. The big drop
  is closure over classes and ingredients (67.5 % to 6.2 %).
- Claim 2 (safety). kg_full: 0/80 plans break a gold rule (both gold modes); strict_milp identical.
  The gold misses no rule that kg_full applies.
- Claim 3 (conflicts). kg_full flags 30/30 conflicts, 0/80 false alarms; every correction set is a
  brute-force minimum and the preferred one; injected targets recalled 4/4.
- Claim 4, partly. Where both prove optimality, Phi1 agrees with HiGHS within 1 %: CBC 61/61,
  CP-SAT 22/22; same correction-set size 22/22 and 4/4.
- Sensitivity. Lexicographic (delta = 0) uses 2.80 preferred foods per plan at the stage-1 adequacy
  optimum; the weighted form loses adequacy as the weight grows.
- Scale. Compilation stays at 2-3 ms up to 6,495 foods; HiGHS proves 6/8 at the full pool.

## What failed or must change before the paper
1. **Zinc has no food data.** v6 added zinc to `nutrients.csv` and `dri.csv`; `foods.csv` has no
   zinc column, so every plan has 0 mg and a 100 % zinc shortfall. That is about 9.1 of the 9.6
   points of "DRI shortfall" in every table (true mean shortfall about 0.5 %: protein 3.1 %, calcium
   1.7 %, vitamin D 0.8 %, kg_full, T1-T3). Phi1 and the adequacy objective carry the same error.
   Fix: zinc from SR Legacy (nutrient 1095; 343/351 foods have a value), then rerun everything.
2. **"Certified optimum" is too strong.** Proven within 1 %: HiGHS 104/110, CBC 84, CP-SAT 27.
   CP-SAT gives a non-minimum correction set on 2/30 (v6_101, v6_106, both at the time limit).
   Scale: CP-SAT proves 0/8 at 2,000 foods and the full pool. CBC finds no plan for 3 feasible
   profiles. The log prints "optimal" for unproven runs. Either longer limits for CP-SAT and CBC, or
   claim agreement only where proven, and say "within a 1 % gap".
3. **The context step is not significant.** kg_no_context breaks the dialysis protein rule
   (CKD+DIAL-Pro, 1.0-1.2 g/kg; plans give 30-51 g/day) on 5 rule-feasible profiles: 5/0 discordant
   pairs, Holm p = 0.125. With 5 dialysis profiles no test can reach 0.05. Report as a count, or
   add profiles in the context cells (changes D3).
4. **No frontier.** `pareto/frontier.csv` predates this run and is cost-based. Q4 is still open.
5. **Rule F1 of kg_full is 0.959, not 1.** All mismatches are rules the KG applies and the gold lacks:
   the energy band (scored separately in the gold: an artefact, remove from F1); hidden-ingredient
   exclusions the gold's FoodOn map does not reach (flour tortilla 24 profiles, soy sauce, peanut
   sauce, fried rice, shrimp dish); mollusks under shellfish allergy (21; FALCPA names crustacean
   shellfish only); hypertension potassium 5,000 mg read as a cap (gold: minimum 3,500). Because the
   gold misses these exclusions, baseline violation rates are lower bounds.
6. **Reporting bugs.** Jaya "proven" 18 = profiles it called infeasible; "kg_full by seed" table has
   an empty seed column.
7. **Paper tools are still v5.** `make_tables.py` reads `results/`, lacks name_filter; no
   `claims.md` or `check_claims.py`.

## What surprised
- name_filter is the best baseline (58.8 %) but still fails on hidden ingredients and classes.
- flat_table and kg_no_hierarchy perform alike (68.8 % vs 67.5 %): a graph without closure adds
  little over a table.
- Prediabetes rules are advice only, so prediabetes profiles are scored on no prediabetes rule.

## Decisions needed
- Approve the zinc fix and a full rerun (second machine).
- Claim 4: longer limits, or the narrower claim.
- Context step: count only, or more context profiles.
- Q4 frontier; approval of `profiles/v6/review_sample.md`.

## Tables and figures: all generated, only some go into the paper (user, 15 Dec 2026)
Every table and figure stays in `make_tables.py` / `make_figures.py`. The paper includes only those
that support a claim:
- In the paper: `tab_ladder` (claims 1-2), `fig_violation_families` (claim 1), `tab_conflicts`
  (claim 3), `tab_solvers` + new `tab_solvers_proof` (claim 4: proof per stage, agreement where both
  runs are proven), `tab_scale` (compile cost), `tab_sensitivity` (objective choice; appendix is
  fine), `gold_table` (appendix).
- Generated, not in the paper: `fig_svr_ladder` (repeats tab_ladder), `fig_solvers` (speed is no
  claim; CP-SAT sits at its time limit), `fig_scalability` (large-pool times are mostly time limits),
  `fig_sensitivity` (repeats the table), `fig_pareto` (cost trade-off supports no claim; appendix at
  most), `tab_seeds` (one seed), `tab_tiers` (T1 is 0 for every system by design).
- At the rewrite: remove the paper's includes of `tab_tiers`, `fig_pareto`, `tab_seeds`; rewrite the
  sentences that use the v5 macros `\rParDm*`, `\rParJain*`, `\rParHtnCkd*` (v6 macros:
  `\rParDmCkd*`, `\rParDial*`, `\rParVegan*`, `\rParPreg*`) and `\rRecheck*` (no v6 recheck yet).
