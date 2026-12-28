# Specification: benchmark v6 profile generator

Status: draft for the author's approval (12 Dec 2026). Nothing is generated or run until this
document is approved.

Target script: `scripts/make_benchmark_v6.py`. Output: `profiles/v6/`.
The v5 generator (`scripts/make_benchmark.py`) stays unchanged, so the earlier results remain
reproducible.

---

## 1. Purpose

Build about 110 **designed** synthetic profiles for the method paper, instead of 450 random ones.

- Every attribute in the KG appears in the benchmark at least twice.
- Every pair of attributes whose rules interact appears together at least twice.
- Preferences are **realistic**: nobody asks for a food that is obviously forbidden for them. The
  safety test comes from foods whose names look acceptable but which are forbidden through a hidden
  ingredient or a subclass.
- Every label (feasible, infeasible, reference correction set) comes from the gold reference or from
  exhaustive enumeration, never from the system under test.

## 2. Before writing the script: fix the data

1. **Timing rules are not food exclusions.** Some `AVOID` rules in `data/drug_rules.csv` say *when*
   to take a drug, not *what* to eat. Examples: target `food` (take on an empty stomach), and
   `dairy` rules with units such as `hours_post_dose` or `hours_before_and_after` (ciprofloxacin,
   tetracycline, omadacycline). A one-day plan without dose times cannot represent them. Change these
   rows to `ADVISES` (timing advice). Keep `AVOID` only for true exclusions, such as aged cheese or
   tyramine for the MAOIs (phenelzine, tranylcypromine, isocarboxazid, selegiline), linezolid and
   isoniazid. Otherwise the target `food` would exclude every food.
2. **Food data.** All 351 foods have a `class`, `allergens` and nutrients filled in. Every composite
   (`C..`) has its ingredients in `data/food_ingredients.csv`. The `status` column says which entries
   have been checked.
3. **Tests.** `poetry run pytest -q` passes after the data changes.

## 3. Inputs

| File | Used for |
|---|---|
| `data/conditions.csv`, `condition_rules.csv`, `condition_exclusions.csv` | conditions and their rules |
| `data/drugs.csv`, `drug_rules.csv` | drugs; the generator treats a drug as plan-changing only if it has an `AVOID` row after the fix in §2 |
| `data/diets.csv`, `diet_rules.csv` | diet patterns: `non_veg` (no restriction), `vegetarian`, `vegan` (§5a) |
| `data/allergens.csv` | allergens and the allergen tree (`parent`) |
| `data/life_stages.csv`, `dri.csv` | life stages, including `pregnant` and `lactating` |
| `data/foods.csv`, `food_classes.csv`, `food_ingredients.csv` | foods, the class tree and ingredient links |
| `data/name_keywords.csv` (**new**, see §9) | words that reveal a class or allergen in a food name |
| `data/gold/gold_reference.csv`, `data/gold/foodon_*.csv` | labels |

Read everything through `kgdiet.kg.KG` and `kgdiet.verify.Gold`, so the generator sees the same
closure as the experiments. Copy no rule logic into the script.

## 4. Output format

One JSON file per profile, `profiles/v6/<id>.json`, using the existing `UserSpec` fields:

```json
{
  "id": "v6_042_T3",
  "tier": "T3",
  "sex": "F", "age": 58, "weight_kg": 68, "life_state": "",
  "kcal_min": 1700, "kcal_max": 1900,
  "conditions": ["t2dm", "ckd3"],
  "allergies": ["fish"],
  "diets": [],
  "drugs": ["atorvastatin"],
  "nutrient_bounds": {},
  "preferred_foods": ["Brown rice (cooked)", "Caesar salad"],
  "objective": "nutrition",
  "query": "",
  "expect_infeasible": false,
  "infeasible_level": "",
  "meta": {
    "design_cell": "pair:t2dm+ckd3",
    "covers": ["t2dm", "ckd3", "fish", "atorvastatin", "pair:t2dm+ckd3"],
    "hidden_preferences": [{"food": "Caesar salad", "reason": "fish via ingredient anchovy (F..)",
                            "path": "Allergen:fish -> ... -> Food:C.."}],
    "ordinary_preferences": ["Brown rice (cooked)"],
    "expected_mcs": [], "mcs_size": null
  }
}
```

Leave `query` empty. Natural-language text is not part of the method, and an empty field avoids any
suggestion that a language model is involved.

## 5a. Diet pattern: every profile has exactly one

Every person follows one of three patterns, and the profile states it:

| Pattern | Excludes (classes in `diet_rules.csv`) | Share of profiles |
|---|---|---|
| `non_veg` | nothing (explicit pattern, no rule rows) | about 50% |
| `vegetarian` | `meat` (red meat, poultry), `fish_seafood` | about 35% |
| `vegan` | `animal_food` (also dairy, egg, honey and other animal products) | about 15% |

Decision for the author: `vegetarian` follows the Academy of Nutrition and Dietetics definition
(lacto-ovo: eggs and dairy allowed), as `diet_rules.csv` does now. If "veg" is meant in the Indian
sense (no eggs), add a `vegetarian,egg_product` row with its own source and record the choice in
the paper.

The `diets` field holds exactly one value. `non_veg` is written out, never left empty, so no
profile is ambiguous.

## 5. Design: tiers and counts

| Tier | Count | Content |
|---|---|---|
| T1 | 8 | One per life stage (including pregnant and lactating, women 19–50); no rules; ordinary preferences only |
| T2 | 30 | One attribute each: every condition (11; dialysis always with `ckd3`), every diet (3), every top-level allergen (10), 6 plan-changing drugs |
| T3 | ≈ 42 | Interacting combinations (§6), filled out with the remaining drugs so that every drug appears at least twice |
| T4 | 10 | A request (`nutrient_bounds`) that contradicts a gold rule: 6 written by hand, 4 injected into T2/T3 copies |
| T4-G | ≈ 10 | Two source statements disagree, with no request (e.g. CKD calcium ≤ 1000 mg against the osteoporosis floor of 1200 mg for women 51+ and men 71+), plus any other disagreement found in §8 |
| T4-S | 10 | Feasible on paper, but no plan exists over the 351 foods (found by search, §8) |

Feasible profiles: about 80. Conflict profiles: about 30. Use a single fixed seed (`--seed 6`).
Designed profiles do not need several random seeds.

## 6. Coverage requirements

The generator must meet every requirement below. It prints a coverage report (§11) and stops with an
error if any requirement fails.

1. **Attributes.** Every condition at least 4 times; every diet pattern at least 15 times (it is
   set in every profile, §5a); every top-level
   allergen at least 3; every drug at least 2; every life stage at least 6 (T1 included).
2. **Interacting condition pairs**, each at least twice, computed from the data, not typed in. Two
   conditions interact if they bound the same nutrient, or if one names the other in `only_if` or
   `except_if`. With the current data this gives 11 pairs, for example `ckd3+dialysis`, `ckd3+t2dm`,
   `ckd3+osteoporosis`, `hypertension+ckd3` and `dialysis+t2dm`.
3. **Drug and condition overlaps**, each at least once: every plan-changing drug together with a
   condition or diet that excludes an overlapping class (e.g. an MAOI with milk allergy or a vegan
   diet), and with a calcium floor where its exclusion removes calcium sources.
4. **Exclusion overlaps**, each at least once: coeliac with wheat allergy; vegan with milk or egg
   allergy; vegetarian with fish allergy; vegan with an MAOI (aged cheese already excluded by the
   diet).
5. **Pregnancy and lactation** with t2dm, hypertension and coeliac, at least once each.
6. **Hidden-ingredient preferences** (§7): at least 15 profiles per exclusion family (allergy,
   diet, condition, drug), and at least 60 profiles in total.

Each profile holds at most 3 conditions, 2 drugs, 2 allergies and 1 diet.

## 7. Preferences

For each profile, compute the excluded foods with `compile_spec` and their provenance paths, then
sort every food into one of three groups:

- **allowed:** not excluded;
- **obviously forbidden:** excluded, and **either** the food's own class or allergen tag is under
  the forbidden class (no ingredient step in the provenance path), **or** its name contains a
  keyword of the forbidden class or allergen (`data/name_keywords.csv`). Examples: "Chicken breast"
  for a vegetarian (own class `poultry`), "Almonds" with a tree-nut allergy (own allergen `almond`),
  "Cheddar cheese" for a vegan (own class `dairy`);
- **hidden forbidden:** excluded **only** through an ingredient step (`HAS_INGREDIENT` in the
  provenance path), **and** the name contains no keyword. Example: "Caesar salad" (anchovy) with a
  fish allergy, or a vegetable soup made with chicken broth for a vegetarian.

Rules:
- `preferred_foods` = 2–4 **allowed** foods (chosen at random from the profile's meal slots), plus
  0–2 **hidden forbidden** foods.
- **Never** choose an obviously forbidden food. This is the fix for the v5 profiles (a vegetarian
  preferring chicken).
- **Diet consistency, checked separately:** no preferred food may have its own class under a class
  that the profile's diet pattern excludes, whatever the keywords say. A vegetarian never prefers a
  meat, poultry or fish food; a vegan never prefers a dairy, egg or meat food. The generator asserts
  this for every profile and stops if it fails.
- Profiles in T1 and T4 have only allowed preferences.
- Record the reason and the path of every hidden preference in `meta.hidden_preferences`.

## 8. Conflict tiers

- **T4:** take a gold rule that applies to the profile and add a request on the far side of it
  (e.g. protein ≥ 90 g with CKD). Keep the six hand-written requests in a list in the script, with a
  comment giving the clinical reason for each.
- **T4-G:** for every combination of conditions and life stage allowed by §10, merge the gold bounds
  (`Gold.resolve_reference`). Keep the combinations where a lower bound exceeds an upper bound and no
  request is involved. List every disagreement found in the coverage report.
- **T4-S:** randomly search attribute combinations plus demanding but rule-compatible requests.
  Keep profiles whose bounds are compatible but whose strict model has no solution (HiGHS, time limit
  60 s, solved to proven infeasibility; drop profiles that only time out).
- **Reference correction sets** for T4, T4-G and T4-S: enumerate every subset of up to 3 statement
  groups (`enumerate_mcs`), store them in `meta.expected_mcs` and the minimum size in
  `meta.mcs_size`.

## 9. Name-filter baseline (new system for the experiments)

`data/name_keywords.csv`: `target_type,target_id,keyword`. Example rows:
`allergen,fish,salmon`, `allergen,fish,tuna`, `class,poultry,chicken`, `class,wheat_product,wheat`,
`class,wheat_product,bread`.

Each keyword list must be written and reviewed by the author, and the paper must state that. The
same file serves two purposes:

1. the generator uses it to tell obvious from hidden exclusions (§7);
2. the new experiment system `name_filter` excludes every food whose name contains a keyword of a
   forbidden class or allergen. It has no closure over ingredients or subclasses, and it uses the
   same numeric rules as `kg_full`. It shows what careful keyword matching achieves without the
   graph.

## 10. Plausibility constraints

The generator never produces:
- `dialysis` without `ckd3`; `dialysis` together with `kidney_transplant`;
- `prediabetes` together with `t2dm`;
- `pregnant` or `lactating` outside women aged 19–50;
- two MAOIs together, or an MAOI with linezolid;
- a drug with a known contraindication for the profile's life stage or condition. Keep this list in
  the script, with a source for each entry; it starts with warfarin and ACE inhibitors (lisinopril)
  in pregnancy.

**Person attributes.** Age is drawn by life stage (19–50, 51–70, 71–85). Weight is drawn from
BMI 20–30 with a height of 1.55–1.70 m (women) or 1.65–1.85 m (men). The energy band is the NASEM
2023 estimated energy requirement for a low-active person, ±100 kcal. Pregnancy and lactation add
energy as NASEM specifies. Record the formula and its source in the script header.

## 11. Self-checks and coverage report

Write `profiles/v6/coverage_report.md` with:
- the number of profiles per tier;
- every requirement in §6, with its required and achieved count (PASS or FAIL);
- the number of preferences per group (allowed, hidden), and per exclusion family;
- the list of T4-G disagreements found;
- the count of plausibility violations, which must be 0;
- the count of preferred foods that are obviously forbidden, and the count that conflict with the
  diet pattern by class; both must be 0. Under the counts, the report lists every preferred food
  with its group (allowed or hidden), so the author can scan them.

The script exits with a non-zero code if any requirement fails.

## 12. Review sample for the author

Write `profiles/v6/review_sample.md` with 10 profiles in readable form (2 from T2, 4 from T3, and 1
each from T1, T4, T4-G and T4-S). Each entry shows: person, conditions, allergies, diet, drugs,
preferred foods marked allowed or hidden, the reason for each hidden food, and the expected label.
**The author approves this sample before any experiment runs.**

## 13. Command line

```powershell
poetry run python scripts\make_benchmark_v6.py --out profiles\v6 --seed 6
```

Expected run time: a few minutes, dominated by the T4-S search and the enumeration of correction
sets.

## 14. Acceptance criteria

- [ ] §2 data fixes done; tests pass.
- [ ] `coverage_report.md` shows PASS on every requirement and 0 plausibility violations.
- [ ] No profile prefers an obviously forbidden food, and no profile prefers a food whose own class
      its diet pattern excludes (two separate checks, both in the coverage report with count 0).
- [ ] Every profile has exactly one diet pattern (`non_veg`, `vegetarian` or `vegan`).
- [ ] Every T4, T4-G and T4-S profile has `expected_mcs` from enumeration.
- [ ] Running the script twice with the same seed gives identical files.
- [ ] The author has approved `review_sample.md`.

## 15. Frontier profiles (cost against adequacy)

Keep the frontier study, but not as part of the 110, and not with the old hand-written profiles
p04, p08 and p10, which belong to the 77-food pool. After the author approves the v6 set, pick 4
feasible v6 profiles that show different trade-offs:

1. type 2 diabetes with CKD (narrow protein window);
2. dialysis (the loosened protein range);
3. vegan with osteoporosis (calcium only from plant foods);
4. pregnancy (high requirements).

Run the epsilon-constraint frontier with 15 points per profile. Store the chosen ids in
`profiles/v6/frontier_ids.txt`, and point `scripts/run_all.py pareto` at that file.
