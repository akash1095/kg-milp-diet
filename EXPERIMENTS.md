# Running the experiments

Branch `method-experiment`. The guide has two parts:

- **Part A, benchmark v6 (new).** Generate the 110 designed profiles, check them, review the
  sample, then run the experiments on them. Start here.
- **Part B, benchmark v5.** Repeats every experiment in the KBS draft
(`paper/kbs_draft`) on Windows, one command at a time, in PowerShell. No Neo4j, Docker or LLM is
needed: the experiments read the KG from the CSV files in memory. Part B takes about 2.5 hours on
2 CPU cores.

Every step writes its own output folder, so you can stop after any step and continue later.

---------------------------------------------------------------------------------------------------

# Part A. Benchmark v6 (about 110 designed profiles)

Specification: "benchmark v6 profile generator". The generator is `scripts\make_benchmark_v6.py`;
the v5 generator is unchanged. Do Steps 0 and 1 of Part B first (setup, and the two environment
variables) if this is a new PowerShell window.

## A1. What changed in the data (read once)

| File | Change |
|---|---|
| `data\drug_rules.csv` | 12 timing rows (take on an empty stomach, separate from dairy, ...) changed from `AVOID` to `ADVISES`: R03 R09 R15 R18 R28 R30 R31 R32 R39 R42 R44 R48. Six drugs keep a real food exclusion: linezolid, phenelzine, tranylcypromine, isocarboxazid, selegiline, isoniazid. |
| `src\kgdiet\kg.py` | The loader stores a timing row as an `ADVISES_TIMING` edge to a food class. Before, an `ADVISES` row with a non-nutrient target would have stopped the loader. |
| `data\name_keywords.csv` | New. Words in a food name that reveal a class or allergen (404 rows). **Drafted by Claude; you must review it.** |
| `data\nasem_energy.csv` | New. NASEM 2023 energy equations (Tables S-3 to S-6) that you supplied. Not re-checked against the report. |

## A2. Run the tests

```powershell
poetry run pytest -q
```

Expected: no failures. The v5 note "52 passed, 18 skipped" may change, because the drug-rule edit
moves rows from `AVOID` to `ADVISES`. If a test fails, send me its name and the last lines.

## A3. Generate the profiles (10 to 20 minutes)

```powershell
poetry run python scripts\make_benchmark_v6.py --out profiles\v6 --seed 6
```

The time goes into solver calls: a feasibility check for every feasible profile, a proof of
infeasibility for every T4-S candidate, and the enumeration of correction sets for T4, T4-G and
T4-S. A first run took 16 minutes on a busy machine. The script prints the number of profiles per
tier and `run time` at the end. The exit code is 0 only if every requirement passes:

```powershell
$LASTEXITCODE        # must print 0
```

Any line that starts with `FAIL` on the screen names the requirement that failed.

**Progress bar (optional).** `pip install tqdm` in the project environment (`poetry run pip install tqdm`) gives a
live bar in the generator (`make_benchmark_v6.py`) and in every experiment step (`run_all.py`), when you run
the command directly in a PowerShell window. Without `tqdm`, or when the output goes to a file (as in
`scripts\run_v6_all.ps1`, which pipes to the log), you get a text line every 50 runs (every 10 profiles in the
generator), for example `ladder runs: 100/660 (12 min 04 s)`. The bar is not added to `pyproject.toml`.

## A4. Check the output

Open `profiles\v6\coverage_report.md` and check:

| Check | Expected |
|---|---|
| Profiles per tier | T1 8, T2 30, T3 42, T4 10, T4-G 10, T4-S 10 (110 in total; 80 feasible, 30 conflicts). Counts of attributes and hidden preferences can differ a little between runs (see A5). |
| Requirements table | every row `PASS` |
| Self-checks | all 0 (plausibility, obviously forbidden preferences, unresolved foods, hidden foods not excluded, feasible profile that is rule-infeasible, conflict without correction sets) |
| Hidden preferences | at least 15 profiles per family (allergy, diet, condition, drug) and at least 60 in total |
| T4-G table | one row per disagreement between source statements. Today: the CKD calcium ceiling (800-1000 mg) against the osteoporosis floor of 1200 mg for women 51+ and men 71+ |

The report also says that the pair `dialysis + kidney_transplant` is not required, because the
plausibility rules forbid it (the spec asks for every interacting pair and also forbids this one).

## A5. Check that a rerun gives the same files

```powershell
poetry run python scripts\make_benchmark_v6.py --out profiles\v6_check --seed 6
$a = Get-ChildItem profiles\v6       | ForEach-Object { "$($_.Name) $((Get-FileHash $_.FullName).Hash)" }
$b = Get-ChildItem profiles\v6_check | ForEach-Object { "$($_.Name) $((Get-FileHash $_.FullName).Hash)" }
Compare-Object $a $b                  # no output = identical
Remove-Item profiles\v6_check -Recurse
```

Expected: no output for T1, T2, T3, T4 and T4-G. **T4-S files (`v6_101` to `v6_110`) and the two `.md`
files may differ.** The T4-S search runs under solver time limits, so a rerun can keep different
candidates (see "Benchmark v6" in `README.md`). This is accepted: T4-S is compared at tier level, and
the experiments use the committed `profiles6`, which is not regenerated. If anything outside T4-S
differs, tell me.

## A6. Review (you decide here; nothing runs before you approve)

1. Open `profiles\v6\review_sample.md` (10 profiles). For each profile check that the person, the
   attributes and the preferences look realistic, that every preference marked *hidden forbidden*
   really looks acceptable by name, and that the expected label is right.
2. Review `data\name_keywords.csv`. In particular, the `aged_cheese` list does not contain the plain
   word "cheese", so "Macaroni and cheese" counts as a hidden food for a linezolid user. Change the
   file if you disagree, then rerun A3 to A5.
3. Review the list `CONTRAINDICATED` at the top of `scripts\make_benchmark_v6.py` (warfarin,
   lisinopril, tetracycline and omadacycline in pregnancy) and the six hand-written T4 requests in
   `T4_HAND`.
4. The paper must say that the keyword list was written and reviewed by you.

## A7. Run the experiments on v6 (after you approve A6)

The ladder now has a sixth system, `name_filter` (see A7a). `run_all.py` reads `profiles\v5` and writes to `results\` unless you pass the two options below.
Use them, so the v5 results stay untouched. I have not run these commands on v6 yet; time the first
one before you start the others.

```powershell
poetry run python scripts\run_all.py ladder      --profiles profiles\v6 --results results_v6 --jobs 2
poetry run python scripts\run_all.py sensitivity --profiles profiles\v6 --results results_v6 --jobs 2
poetry run python scripts\run_all.py solvers     --profiles profiles\v6 --results results_v6 --jobs 2
poetry run python scripts\run_all.py scale       --profiles profiles\v6 --results results_v6
```

Output: `results_v6\ladder\summary.md` and the other summaries. With v6, the whole folder is used where
v5 used only `seed1`. These parts still read v5 and are not updated for v6 yet: `recheck.py`,
`make_figures.py`, and the paper tables (Part B, Step 6).

## A7a. The `name_filter` system (new baseline)

`name_filter` uses the same numeric rules as `kg_full` (energy, nutrient bounds, DRI, meal slots), but
it excludes a food only when the food's **name** contains a keyword of a forbidden allergen or class
from `data\name_keywords.csv`. It follows no ingredients and no subclasses, and it uses the user's own
allergens and the classes that the diet, condition or drug rule names directly. It shows what careful
keyword matching achieves without the graph. Code: `CompileOptions.name_filter` and
`_name_filter_rows` in `src\kgdiet\compiler.py`; the keywords load in `KG.load`.

Quick check (about 5 seconds): compare its exclusions with `kg_full` for a milk allergy.

```powershell
poetry run python -c "from kgdiet.kg import KG; from kgdiet.compiler import compile_spec; from kgdiet.experiment import SYSTEMS; from kgdiet.spec import UserSpec; kg=KG.load(); s=UserSpec.from_dict(dict(id='t',age=40,sex='F',weight_kg=65,kcal_min=1800,kcal_max=2000,allergies=['milk'])).resolve(kg); a=compile_spec(kg,s,SYSTEMS['name_filter']); b=compile_spec(kg,s,SYSTEMS['kg_full']); print('name_filter',len(a.exclusions),'kg_full',len(b.exclusions),'missed',len(set(b.exclusions)-set(a.exclusions)),'over-excluded',len(set(a.exclusions)-set(b.exclusions)))"
```

Expected: `name_filter 61 kg_full 62 missed 10 over-excluded 9`. It misses foods that contain milk only
through an ingredient (for example "Pesto sauce"), and it wrongly excludes foods whose name
contains a keyword but no milk (for example "Almond milk").

## A8. Frontier profiles (cost against adequacy)

The four frontier profiles are in their own folder, `profiles\v6_frontier\`, so they stay out of the
110 and out of `ladder`, `solvers` and `sensitivity`. The ids are in `profiles\v6_frontier\frontier_ids.txt`,
one per line, in this order:

| # | Case | Profile id | What the curve should show |
|---|---|---|---|
| 1 | Type 2 diabetes + CKD | `v6_frontier_t2dm_ckd3` | The cost of staying adequate inside the narrow protein window (0.6-0.8 g/kg) next to the CKD sodium, potassium and calcium rules |
| 2 | CKD + dialysis | `v6_011_T2` | Dialysis loosens protein to 1.0-1.2 g/kg, so the foods and the cost differ from profile 1 |
| 3 | Vegan + osteoporosis | `v6_052_T3` | Whether a calcium floor of 1200 mg is reachable from plant foods alone, and at what cost (this woman is 66, so the floor is 1200 mg) |
| 4 | Pregnancy, no condition | `v6_005_T1` | The cost of adequacy with no disease rule: the reference curve |

Where they come from:

- Profiles 2, 3 and 4 are copies of existing v6 files (`v6_011_T2`, `v6_052_T3`, `v6_005_T1`; re-picked on 16 Dec
  2026 after the profiles were regenerated).
- Profile 1 is new. No feasible v6 profile has type 2 diabetes with CKD and nothing else, because the
  interacting-pair profiles all carry a third condition (dialysis or kidney transplant). I generated it
  with the generator's own code (woman, 66 y, 56 kg, 1800-2000 kcal, conditions `t2dm` and `ckd3`).
- Profile 3 also takes isocarboxazid and hydrochlorothiazide. The MAOI's only exclusion (aged cheese) is
  already excluded by the vegan diet, so it adds nothing.

Run it (15 points per profile; writes `results_v6\pareto\frontier.csv`):

```powershell
poetry run python scripts\run_all.py pareto --profiles profiles\v6_frontier --results results_v6
```

How it finds the profiles: `pareto` looks for `frontier_ids.txt` in the folder given by `--profiles` and loads
each `<id>.json` from the same folder. If the file is missing, it runs the three v5 hand-written profiles
(10 points each).

What to check in `frontier.csv`:

- Each profile has up to 15 points. Cost should not fall as the adequacy gap (`phi1`) shrinks.
- A profile with very few points, or none, means that adequacy is not reachable within its rules
  (profile 3 is the most likely). That is a finding, not an error. Check the profile's rows in
  `coverage_report.md` and the solver status before you report it.

Not yet confirmed: I started this run, but I have not read its result. This is also the first run of
the `frontier_ids.txt` option in `run_all.py`. If it stops with an error, send me the last lines.

## A9. Not done yet

- The `name_filter` system is written (A7a), but I have only checked it on five small profiles. It has
  no unit test, and I have not read `make_tables.py` to see whether it handles a sixth system.
  `make_figures.py` takes its systems from `LADDER`, so it will draw it.
- Rerunning Part B (v5) now also runs `name_filter`, so the v5 ladder has six systems instead of five.
- T4-S files can differ between generations (A5; documented in `README.md`, not in the paper).
- The paper text, tables and figures still describe v5.
- Energy equations: pregnancy uses the equation with a gestation week from 14 to 40 and does not add
  the "+300 UW / +200 NW ..." note; lactation adds 400 kcal (0-6 months) or 380 kcal (7-12 months).
  Confirm that this is what you intend.

## A10. Troubleshooting

- **`FAIL hidden preference ...` or another `FAIL`.** The coverage requirement named in the line was
  not met after a change to the data or the keyword file. Send me the line.
- **`data/name_keywords.csv has no keywords for (...)`.** A class or allergen that can exclude foods
  has no keyword rows. Add rows to the file.
- **`could not realise a feasible profile for cell ...`.** The attributes of one design cell have no
  feasible plan after 60 tries. A data change usually causes this.
- **The run is much slower than 20 minutes.** Close other heavy programs. A stray `python` process
  from an earlier run can take a full core.

---------------------------------------------------------------------------------------------------

# Part B. Reproducing the paper (benchmark v5)

---------------------------------------------------------------------------------------------------

## Step 0. One-time setup

Open PowerShell in the repository.

```powershell
cd D:\Projects\kg-milp-diet
git checkout method-experiment
git status                       # should say "nothing to commit" before you start
```

Install the dependencies. `pyproject.toml` now lists OR-Tools, SciPy and Matplotlib, and pins
PuLP below 3. PuLP 3 no longer ships the CBC solver, and your current `.venv` has PuLP 3.3.2.
`poetry lock` updates the lock file, and `poetry install` then downgrades PuLP to 2.9.

```powershell
poetry lock
poetry install -E data
```

Check that the solvers load. You should see four version numbers and `CBC available: True`.

```powershell
poetry run python -c "import pulp, highspy, ortools, scipy; print(pulp.__version__, ortools.__version__, scipy.__version__); print('CBC available:', bool(pulp.PULP_CBC_CMD(msg=0).available()))"
```

## Step 1. Settings for every new PowerShell window

Set these two variables each time you open a new PowerShell window.

```powershell
$env:KGDIET_BACKEND = "memory"   # read the KG from data\*.csv, not from Neo4j
$env:PYTHONPATH = "src"
```

## Step 2. Run the tests (1 minute)

```powershell
poetry run pytest -q
```

Expected: `52 passed, 18 skipped`. The skipped tests need a running Neo4j server.

## Step 3. Keep a copy of the results in the repo

Each experiment overwrites its folder in `results\`. Keep the current results so you can compare
them with yours.

```powershell
Copy-Item results results_claude -Recurse
```

## Step 4. Inputs (already built; skip unless you change data)

Skip this step to reproduce the paper exactly. The inputs are already in the repo, except the
scale pools.

The scale pools are not tracked by git, so build them once. This takes about 1 minute.

```powershell
poetry run python scripts\build_scale_pools.py          # -> data_scale\n50, n500, n2000, all
```

Run the next commands only after you edit the data:

```powershell
poetry run python scripts\check_nutrients.py            # nutrient values against USDA; changes nothing
poetry run python scripts\build_foodon_closure.py       # data\gold\foodon_closure.csv (needs -E data)
poetry run python scripts\make_benchmark.py --out profiles\v5 --seeds 1 2 3   # about 4 minutes
```

The profiles are generated with fixed seeds, so a rebuild gives the same 450 profiles. The one
exception is the list of reference correction sets for one hard T4-S profile (`s2_147_T4-S`). That
list comes from a search with a time limit, so it can change with machine speed. Use the shipped
`profiles\v5` to match the paper.

## Step 5. Experiments (run in this order)

Run each command separately. The times are from 2 CPU cores. `--jobs 2` runs two profiles at once.

**5.1 Ablation ladder.** Runs 5 systems plus the strict model on 450 profiles. About 60 minutes.

```powershell
poetry run python scripts\run_all.py ladder --jobs 2
```

Output: `results\ladder\runs.csv` and `results\ladder\summary.md`.

**5.2 Solver comparison.** Runs HiGHS, CBC, CP-SAT and Jaya on seed 1. About 40 minutes.

```powershell
poetry run python scripts\run_all.py solvers --jobs 2
```

**5.3 Objective sensitivity.** Runs weighted w in {0, .1, .25, .5, 1, 2} and lexicographic
delta in {0, .05, .25}. About 20 minutes.

```powershell
poetry run python scripts\run_all.py sensitivity --jobs 2
```

**5.4 Independent recheck.** Under 1 minute. This step does not import `kgdiet`; the gold limits
are typed in by hand.

```powershell
poetry run python scripts\recheck.py
```

**5.5 Cost–adequacy frontier.** Covers 3 hand-written profiles. About 3 minutes.

```powershell
poetry run python scripts\run_all.py pareto
```

**5.6 Scale.** Runs pools of 50, 500, 2000 and 6495 foods with HiGHS and CP-SAT. About 30 minutes.
It needs `data_scale\` from Step 4.

```powershell
poetry run python scripts\run_all.py scale
```

**5.7 Figures.**

```powershell
poetry run python scripts\make_figures.py               # -> results\figures\*.pdf and *.png
```

## Step 6. Rebuild the paper's numbers, tables and PDF

```powershell
poetry run python paper\kbs_draft\tools\make_tables.py  # -> paper\kbs_draft\generated\numbers.tex, tab_*.tex
poetry run python paper\kbs_draft\tools\gold_table.py   # -> paper\kbs_draft\generated\gold_table.tex
Copy-Item results\figures\fig_violation_families.pdf, results\figures\fig_pareto.pdf paper\kbs_draft\figures\
cd paper\kbs_draft
latexmk -pdf main.tex                                    # needs MiKTeX or TeX Live
cd ..\..
```

Without LaTeX on the laptop, upload the folder `paper\kbs_draft` to Overleaf and compile
`main.tex` there.

Every number in the text comes from `generated\numbers.tex`, so the PDF shows your numbers. There
is one exception: the paragraph on objective sensitivity in Section 6.2 has its numbers typed in.
Compare it with `generated\tab_sensitivity.tex`.

## Step 7. Check your results against the paper

These values should match exactly, because they depend only on the rules:

| Where | Value in the paper |
|---|---|
| `results\ladder\summary.md`, violation rate (external gold) | nutrient table 81.5 %, flat table 54.1 %, KG no closure 44.4 %, KG no conditions 10.4 %, KG full 0.0 % |
| same, rule-set F1 of `kg_full` | 1.000 |
| same, conflict profiles flagged by `kg_full` | T4 54/54, T4-G 15/15, T4-S 29/30 |
| `results\recheck.txt`, last line | `TOTAL per-plan agreement: 2539/2539` |
| `results\solvers\summary.md` | 0 gold violations for every back end |
| `results\sensitivity\summary.md` | 0 violations for every setting |

These values may differ a little, because they depend on time limits and machine speed:

- solve times;
- the number of profiles with no plan within the time limit (2 for `kg_full` in the paper);
- the one T4-S profile that hit the time limit;
- CBC and CP-SAT status differences in the solver comparison.

A faster laptop usually gives fewer time-outs.

To compare a summary with the copy from Step 3:

```powershell
Compare-Object (Get-Content results_claude\ladder\summary.md) (Get-Content results\ladder\summary.md)
```

## Troubleshooting

- **The experiments fail on `--jobs 2`, for example with a pickling error.** Windows starts worker
  processes in a different way from Linux, and the parallel runs were only tested on Linux. Rerun
  the same step with `--jobs 1`. The results are the same; it just takes about twice as long.
- **`CBC available: False`.** PuLP 3 is still installed. Run `poetry lock` and `poetry install`
  again, then check that `pulp.__version__` starts with `2.`.
- **The planner tries to connect to Neo4j.** `KGDIET_BACKEND` is not set in this window. Repeat
  Step 1.
- **Scale fails because `data_scale` is missing.** Run the first command of Step 4.

## What each script does

| Script | Purpose |
|---|---|
| `scripts\run_all.py` | All experiments (`ladder`, `solvers`, `sensitivity`, `pareto`, `scale`; `rescore` recomputes metrics from saved runs) |
| `scripts\recheck.py` | Independent check of every saved plan against hand-typed gold limits |
| `scripts\make_benchmark.py` | Generates the benchmark profiles (tiers T1, T2, T3, T4, T4-G, T4-S; 3 seeds) |
| `scripts\make_figures.py` | Figures from `results\` |
| `scripts\build_foodon_closure.py`, `build_scale_pools.py` | Data build (the food files themselves are edited by hand) |
| `scripts\check_nutrients.py`, `audit_tags.py` | Data checks: nutrients against USDA; system exclusions against the FoodOn reference |
| `paper\kbs_draft\tools\make_tables.py`, `gold_table.py` | Numbers and tables for the paper |
| `paper\kbs_draft\tools\check_style.py` | Writing checks (pronouns, banned phrases, undefined abbreviations) |

System names in the code and in the paper: `kg_no_hierarchy` = "KG, no closure",
`kg_no_context` = "KG, no conditions", `strict_milp` = "strict".

## What changed on this branch

| Version | Change |
|---|---|
| v4 | Solver-neutral model (`lp.py`, `backends.py`: HiGHS, CBC, CP-SAT, Jaya). New conditions: dyslipidaemia, coeliac disease, osteoporosis; heart failure and gout as advice only. Vitamin D added. Sodium capped at 2300 mg. Warfarin as advice only. Composite foods C17–C19. Gold reference `data\gold\gold_reference.csv`. No LLM parts. |
| v6 | About 110 designed profiles instead of 450 random ones (`make_benchmark_v6.py`). Timing rules in `drug_rules.csv` are advice, not exclusions. New files `name_keywords.csv` and `nasem_energy.csv`. Preferences never name an obviously forbidden food; hidden ones test the closure. `run_all.py` takes `--profiles` and `--results`. |
| v5 | Dialysis added as a treatment status with CKD (protein 1.0–1.2 g/kg; the CKD protein rules apply *except if dialysis*). KDOQI CKD calcium range 800–1000 mg. Soft goals capped at hard ceilings. New tier T4-G (two guidelines disagree). Rule-set F1 counts only the binding bound per nutrient. |

## Open items

0. **v6.** The review sample (A6) is not approved, the keyword file is a draft by Claude, and the
   `name_filter` system has no unit test (A9).

1. **Gold rows.** 7 of 32 rows are verified against the full text. The KDOQI statement numbers for
   calcium (6.2.1?) and for dialysis protein come from secondary sources.
2. **Price source.** Prices in `data\foods.csv` are marked "USDA". The exact dataset and year are
   still to be named.
3. **Files written by Claude, to verify:** `data\food_ingredients.csv`, `data\foodon_map.csv`,
   `data\gold\foodon_rules.csv`, and the imputed values in `data\nutrient_provenance.csv`.
4. **Neo4j.** The new queries in `cypher\templates.cypher` are not yet tested against a live server.
   To test them, run `kgdiet neo4j-load` and then `pytest tests\test_neo4j_backend.py`.
