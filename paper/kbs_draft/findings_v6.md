# Findings memo: v6 run (15 Dec 2026, written from the result files only)

Run: `results_v6/`, second machine, 15 Dec 14:04-18:10; pareto rerun separately on the v6 frontier
profiles (commit `67f0a30`; not in `run_v6.log`). All parts exit 0. Rows: ladder 550 + 110 strict,
solvers 440, sensitivity 720, scale 64, frontier 60. Profiles `profiles/v6` (110; 80 rule-feasible,
30 conflicts). Gold 44 rows (39 yes, 3 secondary, 2 derived). Zinc included (SR Legacy, 343/351
foods). Limits: 90 s per stage (120 s stage 3), 1 thread; "proven" = within a 1 % relative gap.
Not recorded: commit hash and `git status` at run time.
Superseded: the dry-run memo of the morning (git `cd503bf`), whose adequacy numbers had no zinc.

**Verdict: all four claims are supported, claim 4 in the per-stage form. Results are paper-grade
once the review sample is approved (not yet recorded).**

## What held
- **Claim 1, knowledge does the work.** Plans breaking a gold rule (n = 80 rule-feasible):
  nutrient table 75.0 % [65.0, 83.8], flat table 63.7 %, KG without closure 62.5 %, KG without
  conditions 6.2 %, full KG 0 %. McNemar vs full KG, Holm: p < 0.001 for the first three. Closure
  over classes and ingredients removes most violations (62.5 % to 6.2 %). Violations by family:
  184, 114, 114, 5, 0.
- **Claim 2, safety.** Full KG: 0/80 plans break a gold rule, energy band met 80/80, no upper-limit
  breach. The gold misses no rule the KG applies (recall 1.0); rule F1 0.973 (see below).
- **Claim 3, conflicts.** Full KG flags 30/30 conflicts with 0/80 false alarms; every correction set
  is a brute-force minimum and the preferred one; injected targets recalled 4/4. The strict model
  gives no plan for all 30.
- **Claim 4, exact solvers agree (per stage).** Adequacy stage proven: HiGHS 109/110, CBC 103/105,
  CP-SAT 89/108 runs with a plan. Where both runs prove stages 1 and 2, adequacy and preference
  values equal HiGHS: CBC 73/73, CP-SAT 72/72. Every repair with a proven first stage has a minimum
  correction set (CBC 30/30, CP-SAT 15/15). No exact solver's plan breaks a gold rule.
- **Objective.** Lexicographic (delta = 0): lowest shortfall (0.51 %) with 2.79 preferred foods per
  plan. Weighted: similar preference use (2.79-2.99) but shortfall rises to 1.44 % as w grows.
- **Scale.** Compilation 0.1-2.6 ms up to 6,495 foods. Adequacy stage proven: HiGHS 8/8 in every
  pool; CP-SAT 8/8, 7/8, 6/8, 6/8.
- **Frontier** (cost against adequacy, 4 profiles): non-dominated points kept (DmCkd 11 of 15,
  vegan 14, dialysis 15, pregnancy 15); adequacy loss reaches about 0 between 2.7 and 3.8 USD/day.

## What changed from the dry run
- Zinc: DRI shortfall fell from 9.6 % to 0.51 % (full KG). Remaining gaps: protein 3.1 % (11/80
  profiles, kidney protein limits), calcium 1.6 % (8), vitamin D 0.8 % (3); zinc 0.
- Ladder: flat table 68.8 to 63.7 %, KG without closure 67.5 to 62.5 %; others unchanged.
- Claim 4 moved from "CP-SAT proves 27/110" (all stages) to "proves adequacy in 89/108".

## What surprised
- Without condition context, the flat table and the KG raise 5 false alarms each on dialysis
  profiles: the pre-dialysis protein limit and the dialysis protein minimum both apply. The repair
  keeps the limit, so the 5 plans give 33-51 g/day protein against 1.0-1.2 g/kg. This is the whole
  context effect (5/0 discordant pairs, Holm p = 0.062): real, but too few profiles for significance.
- Cost is a stage-3 tie-break, so cost differences between systems are side effects of adequacy:
  the mean full-KG cost is 52 % above the nutrient table, but the median paired difference is 0 and
  the full KG is cheaper in 28/80. Top plans (24-34 USD/day) buy 3 servings of shiitake mushrooms,
  apparently for vitamin D. Do not report a "price of safety".
- Nutrient table shortfall 0.00 % vs full KG 0.51 %: clinical limits (e.g. CKD protein) cost a little
  adequacy, as they should.

## What failed or is weak
1. CP-SAT ended `v6_048_T3` with no plan at 71 s, before its 90 s stage limit; the solver status is
   not saved. HiGHS could not prove that profile's preference stage, CBC found no plan.
2. When a later stage returns no plan, the earlier stages' proof flags are dropped (blank columns).
3. Stage 3 (cost/parsimony tie-break) is rarely proven (HiGHS 85/110 all stages; CP-SAT 0/8 at the
   full pool): describe it as a tie-break, never as optimal.
4. No plan within the limits for rule-feasible profiles: CBC 5, CP-SAT 2, Jaya 4.
5. Rule F1 includes the energy band (scoring artefact). Other mismatches are KG rules the gold lacks:
   hidden-ingredient foods (flour tortilla 24 profiles, soy sauce, peanut sauce, fried rice, shrimp
   dish), mollusks under shellfish allergy (21), hypertension potassium 5,000 mg read as a cap (9).
   Baseline violation rates are therefore lower bounds.
6. No v6 independent recheck (`recheck.py` is v5).

## Decisions needed before the paper text
- Approve `profiles/v6/review_sample.md` (required before these become paper results).
- Claim wording: "adequacy and preference stages proven within a 1 % gap"; cost as a tie-break only.
- Gold: add rows for the mismatches in item 5 (primary text only, you approve each), fix the energy
  artefact, then `run_all.py rescore` (no solve). Or report the mismatches as they are.
- Recheck: update `recheck.py` for v6 and run it, or drop the recheck sentence.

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
