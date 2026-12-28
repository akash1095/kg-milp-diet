# Figure requests for the v6 paper (16 Dec 2026)

The final paper is in the CAS folder (`els-cas-templates/`). Its figures are copied from
`paper/kbs_draft/figures/`, so put any new or redrawn figure there as a vector PDF. Then copy it to
`els-cas-templates/figures/` (or run `python3 tools/export_cas.py <CAS_DIR>` with **no section names**:
that copies generated tables, figures and references.bib, and leaves the sections alone).

## 1. NEW: `fig_dialysis_example.pdf` (Results, Section 6.1, label `fig:dialysis`)

There is a placeholder box in `sections/06_results.tex`. When the PDF exists, remove the `\fbox{...}`
line and uncomment the `\includegraphics` line above it.

**What it must show:** the context effect of claim C1. With applicability conditions, one protein range
applies. Without them, two ranges apply that do not overlap, which gives a false conflict and a harmful
repair.

- **Profile:** `v6_011_T2`: female, 54 years, 56 kg, conditions `ckd3` + `dialysis` (no diet, allergy or drug).
- **Rules** (`data/condition_rules.csv`):
  - R06a/R06b, KDOQI 2020 Guideline 3.0.1: CKD protein 0.55-0.60 g/kg/day, *except if* t2dm | dialysis.
  - R23a/R23b, KDOQI 2020 Guidelines 3.0.3-3.0.4: dialysis protein 1.0-1.2 g/kg/day, no condition.
- **Panel (a), with conditions (`kg_full`):**
  - R06 is suspended (reason: dialysis), and R23 applies.
  - Bound: 56.0-67.2 g/day (1.0-1.2 x 56 kg).
  - Outcome: feasible, plan breaks no gold rule.
- **Panel (b), without conditions (`kg_no_conditions`):**
  - Both apply: [30.8, 33.6] g and [56.0, 67.2] g. The intersection is empty, so the bound conflict is found
    before any solver call.
  - The repair relaxes statement group `KDOQI-3.0.3-3.0.4` (dialysis).
  - The plan has 33.7 g protein. The gold rule `CKD+DIAL-Pro` (1.0-1.2 g/kg) is broken.
  - Source: `results_v6/ladder/runs.csv`, rows `v6_011_T2` / `kg_no_context`, columns `correction_set`
    and `details_ext`.
- **Layout:** two panels side by side. Each panel shows the profile, then the rules applied (suspended rule
  greyed out with its reason), then the protein interval on a number line in g/day (about 25-75 g), then the
  outcome. Mark the empty intersection and the relaxed statement in red in panel (b). Draw the plan's
  protein as a marker on the number line in both panels: 67.2 g in panel (a) (at the top of the dialysis
  range) and 33.7 g in panel (b). Both values are computed from the plan's servings in `runs.csv` and
  `data/foods.csv`.
- **Caption hook (already in the text):** the same happens in all 5 rule-feasible dialysis profiles
  (`v6_011`, `039`, `040`, `041`, `042`). Report it as a count, not as significant (Holm p = 0.062).
- **Format:** full width (`figure*`, `\textwidth`), vector PDF, fonts at least 7 pt, same style as
  `fig_example` (TikZ source in `figures/src/`).
- **Alternative:** add this as panel (c) of `fig_example`. That figure's panel (b) already shows the three
  protein rules, so the two could merge. In that case, delete the placeholder figure and point the text to
  `Fig.~\ref{fig:example}(c)`.

## 2. Small changes to existing figures (optional)

- `fig_violation_families` (made by `scripts/make_figures.py`): the x-axis label says "(external gold, ...)".
  The text now just says "gold reference", so relabel it "Gold-rule violations by family (rule-feasible
  profiles)" and regenerate.
- `fig_example`, `fig_schema` and `fig_overview`: checked against v6. They use rule groups R03/R06/R07/R23
  (as in Table 7) and foods that are still in the pool (couscous, mushroom barley soup). No change is needed.

## 3. Not in the paper (generated only)

`fig_svr_ladder`, `fig_solvers`, `fig_scalability`, `fig_sensitivity` and `fig_pareto`. Tables instead:
`tab_seeds` and `tab_tiers` are not included.
