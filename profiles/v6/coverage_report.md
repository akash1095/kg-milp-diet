# Benchmark v6: coverage report

Profiles: 110 (T1 8, T2 30, T3 42, T4 10, T4-G 10, T4-S 10).
Feasible: 80; conflicts: 30.

## Requirements (spec section 6)

| Requirement | Required | Achieved | |
|---|---:|---:|---|
| condition ckd3 | 4 | 36 | PASS |
| condition coeliac | 4 | 22 | PASS |
| condition dialysis | 4 | 6 | PASS |
| condition dyslipidaemia | 4 | 7 | PASS |
| condition gout | 4 | 10 | PASS |
| condition heart_failure | 4 | 6 | PASS |
| condition hypertension | 4 | 12 | PASS |
| condition kidney_transplant | 4 | 8 | PASS |
| condition osteoporosis | 4 | 24 | PASS |
| condition prediabetes | 4 | 8 | PASS |
| condition t2dm | 4 | 13 | PASS |
| diet jain | 4 | 9 | PASS |
| diet vegan | 4 | 13 | PASS |
| diet vegetarian | 4 | 6 | PASS |
| allergen (top level) egg | 3 | 4 | PASS |
| allergen (top level) fish | 3 | 4 | PASS |
| allergen (top level) milk | 3 | 14 | PASS |
| allergen (top level) mollusc | 3 | 4 | PASS |
| allergen (top level) peanut | 3 | 3 | PASS |
| allergen (top level) sesame | 3 | 4 | PASS |
| allergen (top level) shellfish | 3 | 4 | PASS |
| allergen (top level) soy | 3 | 4 | PASS |
| allergen (top level) tree_nut | 3 | 7 | PASS |
| allergen (top level) wheat | 3 | 5 | PASS |
| drug alendronate | 2 | 4 | PASS |
| drug atorvastatin | 2 | 3 | PASS |
| drug baloxavir | 2 | 5 | PASS |
| drug carbidopa_levodopa | 2 | 3 | PASS |
| drug ciprofloxacin | 2 | 2 | PASS |
| drug cyclosporine | 2 | 3 | PASS |
| drug digoxin | 2 | 2 | PASS |
| drug dolutegravir | 2 | 3 | PASS |
| drug eltrombopag | 2 | 2 | PASS |
| drug esomeprazole | 2 | 3 | PASS |
| drug furosemide | 2 | 2 | PASS |
| drug hydrochlorothiazide | 2 | 3 | PASS |
| drug isocarboxazid | 2 | 3 | PASS |
| drug isoniazid | 2 | 4 | PASS |
| drug levothyroxine | 2 | 2 | PASS |
| drug linezolid | 2 | 6 | PASS |
| drug lisinopril | 2 | 4 | PASS |
| drug lithium | 2 | 3 | PASS |
| drug nilotinib | 2 | 2 | PASS |
| drug omadacycline | 2 | 2 | PASS |
| drug orlistat | 2 | 2 | PASS |
| drug phenelzine | 2 | 7 | PASS |
| drug phenytoin | 2 | 2 | PASS |
| drug prednisolone | 2 | 2 | PASS |
| drug rifampin | 2 | 4 | PASS |
| drug selegiline | 2 | 5 | PASS |
| drug spironolactone | 2 | 3 | PASS |
| drug tetracycline | 2 | 2 | PASS |
| drug tranylcypromine | 2 | 5 | PASS |
| drug warfarin | 2 | 2 | PASS |
| life stage F_19_50 | 6 | 14 | PASS |
| life stage F_51_70 | 6 | 13 | PASS |
| life stage F_71_plus | 6 | 17 | PASS |
| life stage F_lactating_19_50 | 6 | 13 | PASS |
| life stage F_pregnant_19_50 | 6 | 11 | PASS |
| life stage M_19_50 | 6 | 14 | PASS |
| life stage M_51_70 | 6 | 13 | PASS |
| life stage M_71_plus | 6 | 15 | PASS |
| pair ckd3+dialysis | 2 | 6 | PASS |
| pair ckd3+hypertension | 2 | 5 | PASS |
| pair ckd3+kidney_transplant | 2 | 6 | PASS |
| pair ckd3+osteoporosis | 2 | 13 | PASS |
| pair ckd3+t2dm | 2 | 7 | PASS |
| pair dialysis+hypertension | 2 | 2 | PASS |
| pair dialysis+t2dm | 2 | 2 | PASS |
| pair hypertension+kidney_transplant | 2 | 2 | PASS |
| pair hypertension+t2dm | 2 | 2 | PASS |
| pair kidney_transplant+t2dm | 2 | 2 | PASS |
| drug overlap isocarboxazid + allergy:milk | 1 | 1 | PASS |
| drug overlap isocarboxazid + diet:vegan | 1 | 1 | PASS |
| drug overlap isocarboxazid + condition:ckd3 | 1 | 1 | PASS |
| drug overlap isocarboxazid + condition:osteoporosis | 1 | 1 | PASS |
| drug overlap isoniazid + allergy:milk | 1 | 1 | PASS |
| drug overlap isoniazid + diet:vegan | 1 | 1 | PASS |
| drug overlap isoniazid + condition:ckd3 | 1 | 1 | PASS |
| drug overlap isoniazid + condition:osteoporosis | 1 | 1 | PASS |
| drug overlap linezolid + allergy:milk | 1 | 1 | PASS |
| drug overlap linezolid + diet:vegan | 1 | 2 | PASS |
| drug overlap linezolid + condition:ckd3 | 1 | 2 | PASS |
| drug overlap linezolid + condition:osteoporosis | 1 | 1 | PASS |
| drug overlap phenelzine + allergy:milk | 1 | 2 | PASS |
| drug overlap phenelzine + diet:vegan | 1 | 1 | PASS |
| drug overlap phenelzine + condition:ckd3 | 1 | 2 | PASS |
| drug overlap phenelzine + condition:osteoporosis | 1 | 1 | PASS |
| drug overlap selegiline + allergy:milk | 1 | 2 | PASS |
| drug overlap selegiline + diet:vegan | 1 | 2 | PASS |
| drug overlap selegiline + condition:ckd3 | 1 | 1 | PASS |
| drug overlap selegiline + condition:osteoporosis | 1 | 2 | PASS |
| drug overlap tranylcypromine + allergy:milk | 1 | 2 | PASS |
| drug overlap tranylcypromine + diet:vegan | 1 | 1 | PASS |
| drug overlap tranylcypromine + condition:ckd3 | 1 | 2 | PASS |
| drug overlap tranylcypromine + condition:osteoporosis | 1 | 2 | PASS |
| exclusion overlap coeliac+wheat allergy | 1 | 2 | PASS |
| exclusion overlap vegan+milk allergy | 1 | 1 | PASS |
| exclusion overlap vegan+egg allergy | 1 | 1 | PASS |
| exclusion overlap vegetarian+fish allergy | 1 | 1 | PASS |
| pregnant + t2dm | 1 | 2 | PASS |
| pregnant + hypertension | 1 | 1 | PASS |
| pregnant + coeliac | 1 | 1 | PASS |
| lactating + t2dm | 1 | 3 | PASS |
| lactating + hypertension | 1 | 3 | PASS |
| lactating + coeliac | 1 | 4 | PASS |
| hidden preference, family allergy | 15 | 20 | PASS |
| hidden preference, family diet | 15 | 23 | PASS |
| hidden preference, family condition | 15 | 20 | PASS |
| hidden preference, family drug | 15 | 15 | PASS |
| hidden preference, all profiles | 60 | 62 | PASS |

Interacting pairs that the data gives but that section 10 forbids, and so are not required: dialysis+kidney_transplant.

## Preferences

Preferred foods: 315 allowed, 89 hidden forbidden, 0 obviously forbidden required.
Profiles with at least one hidden preference: 62 of 110; by family: allergy 20, diet 23, condition 20, drug 15.

## Self-checks (all must be 0)

- plausibility: 0
- obvious_pref: 0
- unresolved: 0
- limit: 0
- hidden_not_excluded: 0
- feasible_but_rule_infeasible: 0
- conflict_without_mcs: 0

## T4-G: disagreements between source statements found over all condition sets and life stages

| Nutrient | Floor | Ceiling | Combinations (conditions x stage) |
|---|---|---|---:|
| calcium_mg | gold[OST-Ca-F51] calcium_mg min 1200 per_day | gold[CKD-Ca] calcium_mg range 800-1000 per_day | 18 |
| calcium_mg | gold[OST-Ca-M71] calcium_mg min 1200 per_day | gold[CKD-Ca] calcium_mg range 800-1000 per_day | 9 |

## Reference correction sets

- T4: minimum correction-set size 1: 10
- T4-G: minimum correction-set size 1: 10
- T4-S: minimum correction-set size 1: 10
