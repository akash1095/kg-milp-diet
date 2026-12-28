# Paper handoff: rewrite the KBS draft from the frozen v6 results (16 Dec 2026)

Start the paper chat by reading, in this order: this file, `paper/kbs_draft/findings_v6.md` (what the
results say), `docs/HANDOFF_v6.md` sections 3, 6-9 (decisions, guardrails, frozen state) and the writing
rules in project doc `paper/handoff.md`. Use the user's skills: `kbs-tist-latex-writer`,
`academic-paper-writer`, `academic-ai-pattern-guard`, `diet-kg-paper-coach`.

## 1. Frozen state (do not change)

- Results: `results_v6/` (run 16 Dec 2026, commit `60f66d2`; re-scored against FoodOn 2026-09-20; 0 verdicts
  changed). Data, profiles, gold and experiment code are frozen. New issues go to Limitations, never to reruns.
- Every number in the text is a macro from `paper/kbs_draft/generated/numbers.tex` (537 macros), written by
  `tools/make_tables.py`; figures by `scripts/make_figures.py` (also copied to `paper/kbs_draft/figures/`).
  `tools/check_numbers.py` must find no typed number outside `number_constants.txt`.
- Working source: `paper/kbs_draft/sections/`. Submission copy only through `tools/export_cas.py`.
- `sections/07_discussion_tail.tex` is an unused leftover (not in `main.tex`); ignore it.

## 2. Claims and their evidence (the spine of Results and Discussion)

| Claim | Result (macro) | Table / figure |
|---|---|---|
| 1. The knowledge in the graph does the work (closure over classes and ingredients) | plans breaking a gold rule: `\rSvrNut` %, `\rSvrFlat`, `\rSvrNoClos`, `\rSvrNoCond`, `\rSvrFull` (CI: `\rSvr...CI`); McNemar Holm `\rPNut`, `\rPFlat`, `\rPNoClos` (< 0.001), `\rPNoCond` = 0.062 | `tab_ladder`, `fig_violation_families` |
| 2. Compiled models are safe against an independent gold reference | full KG 0/`\rNFeasible`; rule F1 `\rFoneFull` (precision `\rPrecFull`, recall `\rRecFull`) | `tab_ladder` |
| 3. Conflicts are found and repaired minimally | `\rFlFullTFour` etc.: 30/30 flagged, all minimum and preferred, `\rFalseAlarms` false alarms; strict model: no plan | `tab_conflicts` |
| 4. Exact solvers reach the same optimum (per stage) | adequacy stage proven `\rSvHiGHSProvenStageOne`/110, `\rSvCBCProvenStageOne`, `\rSvCPSATProvenStageOne`; agreement where both proven `\rSvCBCPhiEqProven`/`\rSvCBCPhiNProven`, `\rSvCPSATPhiEqProven`/`\rSvCPSATPhiNProven` | `tab_solvers`, `tab_solvers_proof` |
| Objective choice (lexicographic) | shortfall `\rSensLexZeropZeroShort` % with `\rSensLexZeropZeroPref` preferred foods vs weighted | `tab_sensitivity` (appendix is fine) |
| Compilation cost / scale | compile `\rMedCompileMs`-`\rMaxCompileMs` ms; adequacy proven `\rScallHiGHSProvenOne`/8 (HiGHS, 6,495 foods) | `tab_scale` |

Context effect (claim 1, last step): all `\rDialViolNoCond` violations are the dialysis protein rule
(`\rNDialysis` dialysis profiles); report as a count, not as significant.

## 3. What must go from the current draft (it still describes v5)

- Every mention of `name_filter` (removed), seeds (one seed), "certified optimal" (say "proven within a
  1 % gap"; stage 3 is a tie-break, never "optimal").
- v5 macros that no longer exist: `\rParDm*`, `\rParJain*`, `\rParHtnCkd*`, `\rRecheck*` (the PDF does
  not build until they are gone). Frontier macros now: `\rParDmCkd*`, `\rParDial*`, `\rParVegan*`, `\rParPreg*`.
- Includes of `tab_tiers`, `tab_seeds` (appendix "Violation rate by seed") and `fig_pareto` (appendix at most).
- Subsection "Cost of compliance": cost is a stage-3 tie-break. Do not use `\rCostRise` or any "price of
  safety" (median paired cost difference is 0). One sentence on prices: USDA ERS PP-NAP 2017/18.
- The independent-recheck sentence (recheck is v5 only).

## 4. Structure and length (main concern: too many words)

Current body is about 13,800 words. Target about 8,500: let tables and figures carry the numbers; the
text states the finding once and points to the table. Section and subsection titles to be rephrased in
journal style with `kbs-tist-latex-writer`.

| Section | Now | Target | Carry by table/figure instead of prose |
|---|---|---|---|
| Abstract | 219 | <= 250 | -- |
| Introduction | 1,007 | 700 | contributions as a short numbered list |
| Related work | 1,667 | 900 | the existing comparison table carries the positioning; cut per-paper prose |
| Problem statement | 919 | 500 | the existing notation table |
| Method | 3,025 | 1,800 | overview figure + mapping-rule table; move formal proofs to the appendix |
| Case study (KG, gold, benchmark, systems) | 2,359 | 1,100 | KG statistics table; **new** benchmark design table (tier, n, what it tests); systems table; gold details to the appendix |
| Results | 2,150 | 1,300 | **new** "claims and evidence" table opening the section (section 2 above); then one paragraph per claim |
| Discussion | 1,589 | 900 | principal findings in 3-4 sentences; limitations as a compact list |
| Conclusion | 175 | 150 | -- |

New tables or figures worth adding (optional): the claims-and-evidence table; a benchmark design table;
a small worked example of the dialysis case (rules applied with and without condition context, and the
resulting protein bound) to show the context effect concretely; `tab_solvers_proof` (already generated).

Generated but not for the paper: `fig_svr_ladder`, `fig_solvers`, `fig_scalability`, `fig_sensitivity`
(table instead), `fig_pareto`, `tab_seeds`, `tab_tiers`.

## 5. Statements the paper must contain (limitations and disclosures)

- Profiles are synthetic combinations sampled to cover the rules (110: 80 rule-feasible, 30 conflicts;
  author-reviewed); drug-disease suitability is not modelled beyond MAOI combinations and pregnancy.
- The food-name keyword list (hidden vs obvious preferences) was written by the author; hidden preferences
  are few for some families (no hidden foods for peanut, sesame, fish, shellfish allergies).
- The gold reference tests faithful compilation, not clinical validity: `\rGoldRows` rows, `\rGoldVerified`
  verified against full source text, `\rGoldSecondary` secondary, `\rGoldDerived` derived. FoodOn release 2026-09-20.
- The gold misses some exclusions the KG makes (multi-ingredient foods; list in `data/gold/README.md`), so
  baseline violation rates are lower bounds; the potassium upper end (5,000 mg) is enforced by the KG only.
- Context effect rests on 5 dialysis profiles. Stage 3 is rarely proven. Time limits 90 s per stage, 1 thread.
- Do not claim "first to build optimisation models from a KG"; cite Mandarapu and Kunkunuru (2026) (Pattern B).
  "Any exact solver", never "any optimisation model".

## 6. Open items unrelated to results (from `paper/status_2026-12-11.md`)

Author names, affiliation, CRediT; competing interests, funding, GenAI declaration; repository URL or DOI;
the Elsevier `.bst` file; KDOQI statement numbers; 18 bib entries marked TODO-VERIFY; symbol g used for
three things.
