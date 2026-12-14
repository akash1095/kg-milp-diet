# Gold reference

The independent checker (`src/kgdiet/verify.py`, class `Gold`) scores plans in two modes.

| mode | exclusions (allergy, diet, drug-avoid, condition) | quantitative rules |
|---|---|---|
| `legacy` | KG source tables in `data/` re-read with separate code (consistency check only) | `data/condition_rules.csv`, `data/drug_rules.csv` |
| `external` (paper) | FoodOn 2018-11-01 classes (`foodon_rules.csv`, `foodon_closure.csv`) over the ingredient closure | `gold_reference.csv`, combined per profile by the procedure below |

## gold_reference.csv

One row per source statement: `gold_id, scope, rank, nutrient_id, sense, value, unit, basis, applies,
overrides, source, version, statement, quote, url, procedure_step, verified, note`.

Combining procedure (implemented in `Gold.resolve_reference` and `Gold._reference_rules`):

1. general values (`rank=general`; DRI upper levels are applied from `data/dri.csv` as non-semantic checks);
2. disease-specific rows (`rank=disease`) for each condition of the profile;
3. combination rows (`rank=combination`, scope `a+b`) whose conditions are all present replace the rows
   named in `overrides` (e.g. `CKD+T2D-Pro` replaces `CKD-Pro`; `HTN+CKD-K` removes `HTN-K`);
4. otherwise the strictest bound per property, sense and basis.

`sense` = `min`, `max`, `range` (value `lo-hi`) are checked; `advice`, `target`, `alternative`
(equal-rank disagreement, recorded and flagged) and `none` are never checked. `applies` holds tests on
sex and age (`sex=F;age>=51`; `not(...)` negates a group).

`verified`: `yes` (checked against the full source text, quote verbatim), `values-confirmed`
(value, unit, basis and population confirmed from the source or a trusted summary; statement number
and exact quote still to check), `partly`, `secondary`, `abstract`, `press-release`, `no`, `derived`
(computed from other rows, e.g. the CKD + osteoporosis calcium conflict). Runs report, per profile, the applied gold rows that are not `yes`
(`unverified_gold_rows` in `runs.csv`).

## Before the final runs

1. Check every row against the full text; set `verified=yes` where it holds.
2. Commit and tag the file (e.g. `git tag gold-v1`), report the tag in the paper, and rerun.
3. Optional, stronger: a second person (dietitian) writes the rows independently; report agreement.
