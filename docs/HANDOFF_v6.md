# Handoff: benchmark v6 experiments and paper update (14 Dec 2026)

Start every new conversation on this work by reading this file. Then read:
`docs/benchmark_v6_generator_spec.md`, `EXPERIMENTS.md` (Part A), the project docs
`paper/status_2026-12-11.md` and `paper/handoff.md`, and the **Guardrails** below.

Repo: `D:\Projects\kg-milp-diet`, branch `method-experiment`. The user commits; the assistant never
commits. Last commit: `e9100ec` (14 Dec 2026, 10:00 IST).

---------------------------------------------------------------------------------------------------

## 1. The goal

A method paper for Knowledge-Based Systems. Rules held in a knowledge graph (KG) decide which
constraints an optimisation model receives; **any exact solver** then finds a **certified optimal**
plan. The evaluation must show four things:

1. the knowledge in the graph is large and does real work (closure over classes and ingredients);
2. the compiled models are safe against an independent gold reference;
3. conflicts between requests and guidelines are found and repaired minimally;
4. different exact solvers reach the same certified optimum.

Multimorbid diet planning is the case study, not the contribution.

## 2. State on 14 Dec 2026 (checked on the laptop, not assumed)

| Item | State |
|---|---|
| Food KG | 351 foods (58 original, 60 composites, 233 new), 219 ingredient links, 11 conditions, 30 drugs, 23 allergens, 3 diet patterns, 8 life stages |
| Drug timing rules | Fixed. Only 6 `AVOID` rows remain, all cheese or tyramine exclusions (MAOIs, linezolid, isoniazid). Timing rules are now advice. |
| v6 profiles | `profiles/v6/`: 110 profiles (T1 8, T2 30, T3 42, T4 10, T4-G 10, T4-S 10). `coverage_report.md`: every requirement PASS, every self-check 0 (no obviously forbidden preferences; 108 hidden preferences in 66 profiles). `review_sample.md` exists; the author's approval is **not recorded**. |
| Frontier profiles | `profiles/v6_frontier/` (4 profiles) |
| `name_filter` baseline | Written (`CompileOptions.name_filter`); checked on 5 small profiles only; no unit test |
| v6 run (13–14 Dec) | **Failed. No v6 results exist.** The ladder stopped at 500/660 runs with exit 1 and wrote nothing to `../results_v6_v1`. Solvers, sensitivity and scale ended at once with exit -1073741205 (0xC000026B: Windows was shutting down). Cause of the ladder failure: unknown; look for a traceback before rerunning. |
| v6 run on the second machine | The user reports that ladder, sensitivity, solvers, scale and pareto ran. **Outputs not yet checked.** |
| Frontier result | `../results_v6_v1` exists but is **cost-based**, so it is obsolete (decision D6) |
| Paper | Text, tables and figures still describe **v5**. Working source: `paper/kbs_draft/sections/`. Submission copy (CAS template): `D:\Research\Work\DIet Optimisation\my work\els-cas-templates\`, exported with `tools/export_cas.py` |
| Untracked new tool | `paper/kbs_draft/tools/check_numbers.py` (typed-number scanner) and `number_constants.txt` |

## 3. Decisions taken by the user (binding)

- **D1.** No large language model anywhere: method, evaluation, baselines, gold, profiles.
  The `query` field of the profiles stays empty.
- **D2.** Conditions are frozen for this paper. Obesity, rheumatoid arthritis and IBD are kept for
  later.
- **D3.** About 110 **designed** profiles (pairwise covering design), one fixed seed, instead of 450
  random ones.
- **D4.** A large food pool is required. The 77-food pool was a prototype and must not carry the
  paper's claims.
- **D5.** Realistic preferences only. Nobody prefers a food that is obviously forbidden for them,
  such as a vegetarian preferring chicken. Hidden-ingredient foods do the testing.
- **D6.** (Withdrawn 14 Dec 2026, see section 4.) Cost stays, priced from USDA ERS PP-NAP
  2017/2018. No cost result may rest on the old unsourced prices.
- **D7.** Focus: the knowledge represented in the graph, and solving the problem optimally with any
  exact solver. The heuristic (Jaya) is the contrast, not a competitor.
- **D8.** A `name_filter` baseline (keyword matching on food names, no graph) is added to the
  ladder.
- **D9.** Every change goes only into `D:\Projects\kg-milp-diet`. Other folders are read-only
  sources, except the CAS submission folder, which is written only through `export_cas.py`.

## 4. Answers from the user (14 Dec 2026) and what is still open

**Where the work runs.** All computation, code changes and paper updates happen on the second,
more powerful machine. The laptop is used only to sync and to review the paper. The assistant tells
the user whenever any computation is still pending.

| # | Topic | Answer |
|---|---|---|
| Q1 | Gold file | `data/gold/updated_gold_reference.csv`, an enhanced version of `gold_reference.csv`. Not yet installed: the code still reads `gold_reference.csv`. |
| Q2 | Diet patterns | `non_veg`, `vegetarian`, `jain` stay distinct patterns; keep `vegan`. `non_veg` forbids nothing, so the 80 profiles with `diets: []` are non-vegetarian and their results do not depend on the label. |
| Q3 | Vegetarian | Includes eggs (not the Indian definition; the data is not Indian). No data change. |
| Q4 | Frontier | **Open again** now that cost stays. Choose between the cost against adequacy frontier and the adequacy (Φ1) against preference use (Φ2) frontier approved earlier, on the same 4 profiles. The earlier run used the old prices and cannot be reported. |
| Q5 | Third objective | "Use it only if it strengthens the paper's core idea." Assistant's call: keep it as **parsimony** (cost plus a small penalty per different food, as in the code), described as a tie-break and never as a contribution. Without it, ties can be filled with arbitrary foods up to `max_foods`. |
| Q6 | Pregnancy and lactation energy | **Approved as implemented** (EXPERIMENTS.md A9): gestation-week equation without the "+300/+200" note; lactation +400 kcal (0–6 months) or +380 kcal (7–12 months). |
| Q7 | Review | The user has reviewed `data/name_keywords.csv`. Approval of `profiles/v6/review_sample.md` is **not recorded**, and it is needed again if the profiles are regenerated. |

### Gaps found in `updated_gold_reference.csv` (41 rows; 36 `yes`, 3 `secondary`, 2 `derived`)

1. No rows for `prediabetes` (3 KG rules) or `kidney_transplant` (5 KG rules). Safety scores for
   these profiles are not valid without them. **Approved:** the assistant drafts the rows from primary
   source text only (G4); the user approves each row.
2. `CIP-Dairy` is `sense=exclude`, but the label text is about taking dairy *alone* (timing) and the
   KG treats it as advice. **Approved:** change to `advice`.
3. `ORL-Fat` is a numeric cap (fat 30 % of energy), the KG holds it as advice, and the checker
   reads no `rank=drug` rows at all. **Approved:** change to `advice`.
4. Many rows moved to `verified=yes` (including ones that were `no` or `secondary`). The paper reports
   this count, so the user confirms these were checked against the full source text.

### Cost stays (14 Dec 2026; replaces the earlier D6)

- The user reviewed `data/foods_ppnap_2017_2018_final.csv`, to be renamed to `data/foods.csv`. If
  `data/foods.csv` has no `ppnap_food_code` column, the rename has not happened yet.
- Checked against the official USDA file (`pp_national_average_prices_csv.csv`): all 351 raw prices
  and descriptions match. Same foods, order and nutrient values as before.
- Cite: USDA ERS, Purchase to Plate Suite, March 2023 (PP-NAP 2017/2018).
- State in the paper: US national averages; 145 prices imputed by USDA (method `altEC`); 221 exact,
  58 category proxy, 38 close variant, 34 dry-yield adjusted matches; 23 raw foods priced from a
  cooked item. The source of the yield factors is **not recorded**.
- Scale pools get **random** prices (`scripts/build_scale_pools.py`): timing only.
- Do not remove cost. Q4 (which frontier) is **open again**.
- Tests on the laptop with the new prices: 50 passed, 18 skipped, 2 CP-SAT tests failed (`ortools`
  is not installed there), 1 CBC test hung (it also hangs with the old prices). All four solver
  tests must pass on the second machine before the rerun.

### Drug rules (14 Dec 2026)

- The user requires every drug to be evaluated: AVOID foods never appear; ADVISES statements
  restrict nothing, nutrient adequacy is still maximised, and the advice is shown to the user.
- `tests/test_drug_rules.py` checks this for all 30 drugs at compile level (30 passed on the laptop).
- Fixed: advice on foods or dairy (12 of 44 statements) was stored as `ADVISES_TIMING` and never
  read (`kg.py`, `neo4j_kg.py`, `cypher/templates.cypher`). The Neo4j part is **not tested**.
- `CIP-Dairy` and `ORL-Fat` are now `advice` in `updated_gold_reference.csv`.
- Still to do: report the drug evaluation in the paper; the user verifies `foodon_rules.csv` (written
  by Claude, so agreement with it is not independent yet); the `drug_phenelzine` citation is a TODO.

## 5. Next steps, in order (each ends at a checkpoint)

0. **Verify the second machine's first run** (ladder, sensitivity, solvers, scale, pareto): record
   `git rev-parse HEAD` and `git status`, exit codes, 660 ladder rows, a `summary.md` per part, and the
   unproven count. It predates the changes below, so it is a dry run, not the paper's numbers.
1. **Settle what is still open in section 4** (review approval, the drafted gold rows, gold item 4).
2. **Data.** Install the authoritative gold file, then check that every rule-bearing condition and
   drug has gold rows. Change the diet patterns if Q2 says so. Rebuild everything derived from data
   (FoodOn closure, scale pools) and record the build date. Checkpoint: `pytest -q` passes.
3. **Code before the run:**
   - keep cost; record the price source in the data documentation;
   - write the frontier that replaces the cost frontier (Q4);
   - update `make_tables.py`, `make_figures.py` and `recheck.py` for v6: six systems, tiers T4-G and
     T4-S, one seed, hidden-against-obvious exclusions per system, rules against derived exclusions;
   - write a unit test for `name_filter`;
   - write `paper/kbs_draft/claims.md` (claims ledger) and `tools/check_claims.py`.

   Checkpoint: tests pass; the user sees the list of changes.
4. **Profiles.** Regenerate if the data or diets changed. Then `coverage_report.md` must show all
   PASS and all self-checks 0, and the user approves `review_sample.md`. Checkpoint: written approval.
5. **Run** (on the second machine; the cloud copy stops when the chat goes idle). Commands are in
   EXPERIMENTS.md A7 and A8. After the run, check every part's exit code, the run count (660 for
   the ladder) and that each `summary.md` exists, **before** reporting anything. Checkpoint: a
   run report with exit codes.
6. **Findings memo** (one page) written from the results alone: what held, what changed, what
   surprised, what failed. The user reads it. Checkpoint: user's comments.
7. **Paper.** Run `make_tables.py`, `gold_table.py` and `make_figures.py`, then `check_claims.py`
   and `check_numbers.py`. Rewrite in this order: Results → Discussion → Introduction (contributions)
   → Conclusion → Abstract and highlights. Then export with `export_cas.py` and check the PDF.
   Checkpoint: user review of the changed paragraphs.

## 6. Guardrails: mistakes made so far, and the rule that prevents each

These mistakes happened in earlier conversations. **None of them may happen again.**

| # | What went wrong | Rule from now on |
|---|---|---|
| G1 | A prototype (77 hand-picked foods, the prototype's benchmark script) was turned into the paper's main results, and nobody told the user it was prototype-grade. | Before any experiment, write a **design check**: every input (foods, profiles, gold, baselines, time limits) marked *prototype-grade* or *paper-grade*, with what is missing. The user approves it. Nothing becomes a paper result without that approval. |
| G2 | Implausible profiles: a vegetarian "preferring" chicken and salmon, a fish allergy "preferring" salmon. Found by the user, not the assistant. | Automatic checks (obvious preferences = 0, diet consistency by class = 0) **and** the user reads a review sample before any run. |
| G3 | Scrutiny went to the gold reference, while inherited inputs (food pool, profile design) were never questioned. | Apply the same scrutiny to every input, especially inherited ones. List known weaknesses unprompted, before reporting results. |
| G4 | Values from AI-written summaries were close to entering the gold: a "net recommendation" of 0.8 g/kg protein, a 1500 mg calcium "cap", a wrong conversion ("2300 mg ≈ 1 g Na"), an outdated potassium value (4700 mg). | Only values from the primary source text enter the gold or the KG. Summaries are leads, never evidence. Mark anything else `secondary`. |
| G5 | The cost frontier and cost results were built on prices without a source. | No result may rest on data without a documented source. Prices now come from PP-NAP. |
| G6 | Derived data went stale: the scale pools were built before the v5 rule changes, so the scale table used old rules. | After any data change, rebuild all derived data (closure, pools, profiles) and record the build date in the report. |
| G7 | Results were reported or written into the paper before being read: the frontier was "not yet confirmed"; a run ended with exit 1 and wrote nothing. | Never report a result before reading its output and checking the exit code, run counts and summary files. A failed or partial run is reported as failed. |
| G8 | Old interpretations risked surviving new numbers. | A claims ledger and `check_claims.py` after every rerun; the findings memo is written **before** any prose is changed. |
| G9 | Numbers were typed into the prose. | Every number in the text is a macro from `numbers.tex`; `check_numbers.py` must report none outside the list of fixed constants. |
| G10 | Concurrent edits: another session edited the sections while this one synced files; a locked file (`gold_reference.csv`) made a sync half-complete. | Before writing any file, compare checksums with the last known version; never overwrite a file someone else changed; after copying, verify every file arrived. A half-complete sync is reported at once. |
| G11 | Long cloud runs were killed when the chat went idle, and Windows shutdown killed a laptop run. | Long runs go on the laptop with sleep and shutdown disabled, or the chat stays busy; the log is checked before anything is claimed. |
| G12 | Scope crept towards new conditions (obesity, RA, IBD) late in the work. | Scope changes need the user's explicit decision; the conditions are frozen (D2). |
| G13 | Timing pools (keyword-tagged foods) could be mistaken for safety evidence. | Safety claims only on foods whose classes and ingredients are curated; timing pools are labelled "timing only" everywhere. |

## 7. Writing rules (from `paper/handoff.md`)

- No "we", "our", "they" or "their". British English. Define each abbreviation once.
- The user's skills: `kbs-tist-latex-writer`, `academic-paper-writer`,
  `academic-ai-pattern-guard`, `diet-kg-paper-coach`.
- Do not claim "first to build optimisation models from a KG". Cypher pre-evaluation is Pattern B of
  graph-grounded optimisation (cite Mandarapu and Kunkunuru 2026).
- The gold reference tests faithful compilation; it is not clinical validation. State that the
  profiles are synthetic, that the keyword list was written by the author, and how much of the gold
  is verified.
- "Any exact solver" — never "any optimisation model": the heuristic cannot prove optimality.

## 8. Decisions and changes, 15-16 Dec 2026 (supersede the rows above where they differ)

- **Review sample approved** by the user on 16 Dec 2026 for the profiles regenerated that day
  (`profiles/v6`, seed 6; all coverage requirements PASS, all self-checks 0). Accepted as is: drugs are
  drawn without checking drug-disease suitability (e.g. lithium with dialysis, alendronate without
  osteoporosis). The paper must say that profiles are synthetic combinations sampled to cover the rules,
  and that drug suitability is not modelled beyond MAOI combinations and pregnancy contraindications.
- **D5 made concrete**: the user marked which dish names reveal a restriction (chili con carne,
  burgers, sandwiches, tortilla dishes, lo mein, chow mein, fish sticks, minestrone, pot pie for gluten;
  French toast, coleslaw, tartar sauce, pancakes, waffles for egg; trail mix, hummus, pesto, quesadilla,
  cheese-named dishes, ...). Encoded in `data/name_keywords.csv`. Bean burrito stays hidden. Peanut,
  sesame, fish and shellfish allergies now have no hidden foods; bean burrito is the hidden preference
  in about 17 profiles (a limitation to state).
- **Generator**: rejects an allergy whose foods the diet already excludes (except the overlap cells);
  injected conflicts never target energy (the energy band is hard in the repair).
- **D8 reversed**: `name_filter` removed from the experiments (not a valuable contribution). The keyword
  list stays (the generator uses it). Ladder: 5 systems + strict = 660 rows.
- **Zinc** was missing from `foods.csv` and `NUTRIENT_COLUMNS` (100 % zinc shortfall in every plan);
  added from SR Legacy (343/351 foods; 8 imputed 0). Test: `tests/test_nutrient_data.py`.
- **Proof per stage** (`proven1`-`proven3`) is recorded; claim 4 is stated on stages 1-2 ("proven
  within a 1 % gap"); stage 3 is a tie-break, never called optimal.
- **Frontier (Q4)**: cost against adequacy, 4 profiles in `profiles/v6_frontier` (`v6_frontier_t2dm_ckd3`,
  `v6_011_T2`, `v6_052_T3`, `v6_005_T1`; re-picked 16 Dec). Run pareto with
  `--profiles profiles/v6_frontier`; only non-dominated points are plotted and reported.
- **Tables and figures**: all generated; the paper includes only those listed in
  `paper/kbs_draft/findings_v6.md`. Findings memo: same file (rewrite after every run).
- Cost is a stage-3 tie-break: never report a "price of safety".

## 9. Frozen state for the paper (16 Dec 2026)

- Results: `results_v6/` from commit `60f66d2` (run 16 Dec 00:39-03:49), re-scored 16 Dec against the FoodOn
  2026-09-20 closure (0 verdicts changed). Tables and figures regenerated from it.
- **Data and code are frozen.** No further changes to profiles, KG data, gold or experiment code before
  submission. New issues go to the paper's limitations (`data/gold/README.md`, Known gaps), not to reruns.
- Dropped for now: the independent recheck (v5 only). Not applied: gold corrections A1-A3/B1-B5 (listed as gaps).
- Next: paper rewrite from `paper/kbs_draft/findings_v6.md` (Results, Discussion, Introduction, Conclusion,
  Abstract), then `check_numbers.py` and export.
