# Findings memo: v6 run (16 Dec 2026, written from the result files only)

Run: `results_v6/`, 16 Dec 00:39-03:49, commit `60f66d2` with no uncommitted changes
(`results_v6/run_commit.txt`; only `scripts/run_v6_all.sh` changed before the results commit
`3526162`). All parts exit 0. Rows: ladder 550 + 110 strict, solvers 440, sensitivity 720, scale 64,
frontier 60 (4 x 15). Profiles: `profiles/v6` regenerated 16 Dec (seed 6; all coverage requirements
PASS, all self-checks 0; review sample approved 16 Dec, drug suitability not modelled). Gold 44 rows
(39 yes, 3 secondary, 2 derived). Zinc in foods and scale pools. Limits 90 s per stage (120 s for
stage 3), 1 thread; "proven" = within a 1 % relative gap.
Supersedes the memo of 15 Dec (profiles with obvious preferences; git `cd503bf` and later).

**Verdict: all four claims are supported (claim 4 per stage). The inputs are approved, so these are
the paper's results.**

## What held
- **Claim 1, the knowledge does the work.** Plans breaking a gold rule (80 rule-feasible profiles):
  nutrient table 71.2 % [61.3, 81.2], flat table 59.5 % (79 planned), KG without closure 57.5 %,
  KG without conditions 6.2 %, full KG 0 %. McNemar against the full KG, Holm: p < 0.001 for the
  first three. Closure over classes and ingredients removes most violations (57.5 % to 6.2 %).
  Violations by family (allergy/diet/drug/condition): 19/40/12/68, 16/39/10/36, 17/40/11/31,
  0/0/0/5, 0.
- **Claim 2, safety.** Full KG: 0/80 plans break a gold rule; energy band met; no upper-limit
  breach. Gold recall of the KG rule set 1.0; rule F1 0.976 (mismatches below).
- **Claim 3, conflicts.** Full KG flags 30/30, 0/80 false alarms; every correction set is a
  brute-force minimum and the preferred one; injected targets recalled 4/4. The strict model gives
  no plan for all 30.
- **Claim 4, exact solvers agree (per stage).** Adequacy stage proven: HiGHS 109/110, CBC 103/105,
  CP-SAT 87/109 runs with a plan. Where both runs prove stages 1 and 2, adequacy and preference values
  equal HiGHS: CBC 72/72, CP-SAT 70/70. Every repair with a proven first stage has a minimum correction
  set (CBC 30/30, CP-SAT 15/15); CP-SAT's 2 non-minimum sets (v6_084, v6_107) are unproven runs.
  No exact solver's plan breaks a gold rule.
- **Objective.** Lexicographic (delta = 0): lowest shortfall (0.36 %) with 2.71 preferred foods per
  plan; weighted forms use 2.74-2.86 preferred foods with shortfall 0.50-0.96 %.
- **Scale.** Compilation 0.1-2.4 ms up to 6,495 foods. Adequacy stage proven: HiGHS 8/8 in every
  pool; CP-SAT 8/8, 7/8, 7/8, 5/8 (all stages: CP-SAT 0/8 at 2,000 and 6,495 foods).
- **Frontier** (cost against adequacy; non-dominated points only): T2DM+CKD 11 points (6 proven),
  dialysis 15 (14), vegan+osteoporosis `v6_052` 14 (12), pregnancy 15 (10). Adequacy loss falls to
  about 0 between 2.7 and 3.8 USD/day.
- Remaining shortfall (full KG, T1-T3): protein 2.6 % (11/80 profiles, kidney protein limits),
  calcium 0.8 % (4), vitamin D 0.6 % (2); zinc 0.

## What changed from the 15 Dec run (profiles regenerated)
- Baseline violation rates are 3-5 points lower (75.0 to 71.2, 63.7 to 59.5, 62.5 to 57.5). The
  profile set is new (different people), so the change cannot be attributed to any one cause.
- Full KG, conflicts and per-stage agreement unchanged in substance.

## What surprised
- The whole context effect is the dialysis protein rule: without condition context, flat table and
  KG raise 5 false alarms each on dialysis profiles (CKD protein limit and dialysis minimum both
  apply), and the repaired plans breach 1.0-1.2 g/kg in all 5 (v6_011, 039, 040, 041, 042).
  5/0 discordant pairs, Holm p = 0.062: report as a count.
- The flat table once picks a non-minimum correction set (v6_086: relaxes a KDOQI group and the user
  request); the full KG never does.
- Cost is a stage-3 tie-break: full KG minus nutrient table, mean +3.05 USD/day but median 0.00
  (full KG cheaper in 30, dearer in 32). Do not report a "price of safety".

## What failed or is weak
1. No plan within the limits for rule-feasible profiles: CBC 5 (v6_009, 047, 048, 051, 053),
   CP-SAT 1 (v6_043), Jaya 6, flat table 1 (v6_047). Full KG HiGHS: none.
2. Stage 3 (tie-break) is rarely proven (HiGHS 81/110 all stages; CP-SAT 0/8 at large pools):
   describe it as a tie-break, never as optimal.
3. When a later stage returns no plan, the earlier stages' proof flags are dropped; the CP-SAT status
   is not saved.
4. Rule F1 includes the energy band (scoring artefact). Other mismatches are exclusions the gold
   misses because of its FoodOn mapping (flour tortilla mapped to generic "tortilla"; soy sauce, which
   contains wheat, and the three dishes containing it; abalone, not reached by the gold diet rules),
   and the hypertension potassium range, whose upper end (5,000 mg) the KG enforces and the gold does
   not. Baseline violation rates are therefore lower bounds.
   Found and fixed 16 Dec: the FoodOn closure was stale (built before 115 foods were moved to more
   specific classes). Rebuilt from FoodOn release 2026-09-20 and all scores recomputed (`rescore`,
   plans unchanged): **0 plan verdicts changed** in ladder, sensitivity and solvers. Rule F1 (energy
   band now excluded): nutrient table 0.345, flat table 0.538, KG without closure 0.567, KG without
   conditions 0.961, full KG 0.989 (precision 0.981, recall 1.000). Remaining gaps are listed in
   `data/gold/README.md` (Known gaps) and go to the paper's limitations.
5. No v6 independent recheck (`recheck.py` is v5).
6. Hidden preferences are less varied (bean burrito, baked beans and tomato soup dominate); peanut,
   sesame, fish and shellfish allergies have none. State as a limitation.

## Decisions (user, 16 Dec 2026): data frozen
- No further data or gold changes. Remaining gold gaps and the potassium upper end are reported as
  limitations (baseline violation rates are lower bounds).
- The independent recheck is dropped from the paper for now (`recheck.py` is v5 only).
- Paper text is written from this state only.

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
