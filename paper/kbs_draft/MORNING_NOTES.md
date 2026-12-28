# Notes for the v5 rerun (10 Dec 2026)

Everything below "v4 notes" is the earlier overnight note. Read this part first.

## What changed in v5
- **Dialysis** is now a treatment-status condition that occurs together with CKD. The CKD protein rules
  (R06, R07) and the ADA target (R03) carry *except if dialysis*. R23 sets dialysis protein at 1.0–1.2 g/kg.
- **CKD calcium** (R22, KDOQI 6.2.1) is 800–1000 mg, with *except if dialysis*. With osteoporosis
  (≥1200 mg for women 51+ and men 71+) this is a real conflict between two guidelines, which gives the new
  tier **T4-G** (5 per seed).
- **Goals are capped** at the merged hard ceiling (`compiler._cap_goals`). The protein goal no longer
  exceeds the CKD ceiling.
- **Rule-set F1** now counts only the binding bound per (sense, nutrient), as gold step 4 does
  (`compiler.semantic_rule_set`). Without this, CKD + osteoporosis showed a false F1 below 1.
- Gold: `CKD-Ca` is now enforced, plus new rows `CKD+DIAL-Pro` (override) and `CKD+OST-Ca`
  (recorded conflict). `verify.resolve_reference` now lets an override also replace another combination
  row. `scripts/recheck.py` knows about dialysis and CKD calcium.
- Benchmark `profiles/v5`: 450 profiles (150 per seed), 351 rule-feasible.

## v5 headline results (external gold, all seeds)
- kg_full: 0 violations out of 349 plans. F1 = 1.000. Recheck agrees on 2539 of 2539 plans.
- No closure: 44.4%. Flat table: 54.1%. Nutrient table: 81.5%.
- **No conditions: 10.4%.** All 36 are dialysis profiles. The system wrongly flags them infeasible, then the
  repair relaxes the *dialysis* statement and returns too little protein. Contribution (i) now has a safety
  result, not just a precision one. Extra bounds that do not apply: 111 of 345 profiles.
- Conflicts: T4 54/54, T4-G 15/15, T4-S 29/30 (one hit the time limit). Every correction set was minimum
  and preferred. In T4-G the repair relaxed the osteoporosis floor 11 times and the CKD ceiling 4 times
  (both have equal weight; the slack stage breaks the tie).
- Solvers (seed 1): HiGHS, CBC and CP-SAT give 0 violations. One CP-SAT T4-S correction set was
  non-minimum because the repair hit its time limit.
- Frontier: the hypertension + CKD profile now reaches zero shortfall, because the protein goal is capped.
  The Jain + CKD profile keeps a vitamin D shortfall.

## What I changed in the paper (cloud copy; merged on sync)
Sections 04 (goal cap), 05 (rule base, rule table, gold, benchmark with six tiers), 06 (all v5 numbers;
new paragraphs on the conditions ablation, T4-G, timeouts and solvers), 07 (principal findings,
limitations), 08, 00 and appendix (T4-G generator text). `drafts/v5_changes.tex` holds the same text as
separate blocks.

## Still open
- KDOQI statement numbers for calcium (6.2.1?) and dialysis protein need checking in the full text.
- Price source: the paper says "USDA" with a TODO. Please name the exact dataset and year.
- The sensitivity paragraph still has typed-in numbers (updated to v5).

# v4 notes (7 Dec 2026)

# Morning notes: overnight run and exploratory KBS draft

Branch `method-experiment`, nothing committed. Every change is in this repo.
Your existing `paper/main.tex`, `paper/references.bib` and `paper/main.pdf` are untouched.
The draft is in `paper/kbs_draft/` (`main.tex` → `main.pdf`). Build it with `latexmk -pdf main.tex`.
Regenerate the numbers and tables with `python paper/kbs_draft/tools/make_tables.py` and
`python paper/kbs_draft/tools/gold_table.py`, run from the repo root.

## What was done (handoff "Next tasks")
1. Fixed the bug in `model.py` (servings now ≤ max_servings·y). The model was then rewritten as solver-neutral:
   `lp.py` holds the model and `backends.py` runs HiGHS, CBC, CP-SAT and Jaya.
2. Ported the pipeline from `kg-milp-diet-claude-outputs` with no LLM parts. Your `llm.py` is untouched.
   The LLM hooks in `cli.py` are left as they were.
3. KG: 8 conditions (dyslipidaemia, coeliac, osteoporosis, heart failure and gout added), vitamin D,
   gluten classes, 3 new single foods and 3 new composite foods (77 foods in total), the TARGETS rule type
   and the per_rda basis.
4. Gold reference: `data/gold/gold_reference.csv`, 30 rows. 7 are verified against the full text.
   The others are marked partly/secondary/abstract/no in the `verified` column. Nothing is frozen.
5. Profiles `profiles/v4/seed1..3`: 133 each (399 in total, 318 rule-feasible). All experiments have run:
   ladder (3 seeds × 5 systems + strict), independent recheck (agreed on every plan), solver comparison
   (seed 1), objective sensitivity, cost–adequacy frontier and scale (SR Legacy pools of 50 to 6,495 foods).
   Results are in `results/` (gitignored), with a `summary.md` in each folder and figures in `results/figures`.
6. Draft: every section is written. Numbers come from `generated/numbers.tex`, so a rerun updates the text.

## Headline numbers (external gold)
- kg_full: 0 violations on all rule-feasible plans. Rule-set F1 = 1.000.
- No closure: 47.3% of plans break a rule (flat table 47.6%, nutrient table 79.6%).
- No applicability conditions: **0 violations**, but extra bounds in 77/311 profiles (precision 0.905),
  higher shortfall and cost. Reason: in this rule base every only-if/except-if *narrows* the rules, so
  dropping the conditions can only over-restrict. This is written up honestly in the Results and
  Discussion. It changes the story of contribution (i): conditions buy precision, not safety, here.
  Adding a rule that *loosens* a bound under a condition would make the ablation show violations.
  An example is dialysis protein of 1.0–1.2 g/kg (KDOQI); it would need a dialysis condition. **Your decision.**
- Repair: a minimum and preferred correction set in 81/81 conflict profiles. All injected requests were found.
- Solvers: HiGHS, CBC and CP-SAT all give 0 violations, and their correction sets have the same minimum
  size. Status differences (6 each) all come from time limits. Jaya gives safe plans but worse adequacy,
  and it cannot certify infeasibility or repair.
- 4 rule-feasible kg_full profiles got no plan within 10 s/stage. These are CKD with HTN or T2D, with a
  protein window of 4–11 g. One reran with 60 s and solved in 64 s. They are reported as failures.

- Objective settings never changed safety (0 violations in every setting). The lexicographic objective
  with δ=0 gives the lowest shortfall.
- Scale: compilation takes under 7 ms even with 6,495 foods, and every profile gets a plan. Solving is the
  bottleneck: HiGHS median 36 s, CP-SAT 80 s. Optimality proof is often lost at full size.

## Flags and decisions for you
0. **Protein goal in CKD:** the DRI protein RDA stays a soft goal, but the CKD hard ceiling (0.6 g/kg) lies
   below it. So every CKD profile carries a fixed shortfall, which also makes the nutrient-table baseline look
   better on adequacy. This is stated in Results 6.2 and in Limitations. Suggested fix: cap goals at the hard
   upper bound, then rerun.
1. **KDOQI calcium 800–1000 mg/day in CKD** is not encoded. With osteoporosis (1200 mg, women 51+) this
   gives a real conflict between two guidelines, which is a good showcase for the repair. It is in the gold
   file as row `CKD-Ca` (not used in scoring). Decide whether to add it and rerun.
2. Dyslipidaemia saturated fat is 6% of energy from AHA/ACC 2013, because the 2026 guideline gives no number.
3. KDOQI protein is stated per kg of *ideal* body weight, but the model uses actual weight.
4. KDIGO 2024 and 2026 rows are recorded as alternatives and are not enforced.
5. Statement id `AHA17-K` now points to the 2025 AHA/ACC statement. Rename it when you next regenerate
   (the ladder and expected MCS use the id).
6. Prices in `foods.csv` have no documented source. The paper says cost is in "units of the food table".
   Please give the price source.
7. The Jain definition comes from a secondary source (Dundas 2002). Honey and mushrooms are not modelled.
8. The Neo4j template additions (`q_condition_forbidden_foods`, `q_drug_advice`, TARGETS) have not been
   tested against a live Neo4j.
9. ADA Standards 2026 section numbering is taken from 2025. Check it.
10. Earlier uncommitted changes (cli.py, neo4j_kg.py, README) were not on this branch. Where are they?
11. TODOs in `main.tex`: authors, affiliation, repository URL, CRediT, competing interests, GenAI statement.
12. `results/_claude_sync/` is a temporary sync folder (gitignored). It can be deleted.
13. `data/gold/gold_quantitative_TEMPLATE.csv` exists only in the cloud copy and was not copied back on
    purpose. It is superseded by `gold_reference.csv`.

Note: the sensitivity paragraph in Results 6.2 has its numbers typed in. All other numbers come from
`generated/numbers.tex`.

## Suggested review order
Abstract → Section 6 (Results) → 7.1 (Principal findings) → 7.3 (Limitations) → gold table in Appendix C.
