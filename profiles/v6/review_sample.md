# Review sample: 10 profiles for the author's approval

Approve this sample before any experiment runs. Preferences marked *hidden forbidden* are foods whose name looks acceptable but that are excluded through an ingredient, a subclass or a tag.

### v6_002_T1 (stage:F_51_70)

- Person: woman, 69 y, 75 kg, 2000-2200 kcal
- Conditions: -
- Allergies: -
- Diet: -
- Drugs: -
- Preferred foods:
  - Potato salad with egg: allowed
  - Chickpeas (cooked): allowed
  - Milk (2% fat): allowed
  - Strawberries: allowed
- Expected label: feasible

### v6_031_T2 (allergen:tree_nut)

- Person: man, 79 y, 73 kg, 2200-2400 kcal
- Conditions: -
- Allergies: tree_nut
- Diet: -
- Drugs: -
- Preferred foods:
  - Yogurt parfait with fruit and granola: **hidden forbidden**, allergen tree_nut (allergy) via ingredient Almonds (F14)
  - Green peas (cooked): allowed
  - Parmesan cheese: allowed
  - Blueberries: allowed
  - Orange: allowed
- Expected label: feasible

### v6_035_T2 (drug:linezolid)

- Person: woman, 19 y, 66 kg, 2550-2750 kcal, lactating
- Conditions: -
- Allergies: -
- Diet: -
- Drugs: linezolid
- Preferred foods:
  - Bean burrito: **hidden forbidden**, class aged_cheese (drug) via ingredient Cheddar cheese (F40)
  - Avocado: allowed
  - Greek yogurt (plain nonfat): allowed
  - Barley (pearled, cooked): allowed
- Expected label: feasible

### v6_039_T3 (pair:ckd3+dialysis+hypertension)

- Person: woman, 64 y, 59 kg, 1850-2050 kcal
- Conditions: ckd3, dialysis, hypertension
- Allergies: wheat
- Diet: -
- Drugs: linezolid, lithium
- Preferred foods:
  - Mashed potatoes (whole milk and butter): allowed
  - Shrimp and vegetables (Chinese): **hidden forbidden**, allergen wheat (allergy) via ingredient Soy sauce (soy and wheat, shoyu) (G227)
  - Avocado: allowed
  - Peanut sauce (peanut butter and soy sauce): **hidden forbidden**, allergen wheat (allergy) via ingredient Soy sauce (soy and wheat, shoyu) (G227)
  - Broccoli (raw): allowed
  - Greek yogurt (plain nonfat): allowed
- Expected label: feasible

### v6_051_T3 (drug:isocarboxazid+allergy:milk+condition:ckd3)

- Person: woman, 75 y, 69 kg, 1800-2000 kcal
- Conditions: ckd3, prediabetes
- Allergies: milk
- Diet: -
- Drugs: isocarboxazid, alendronate
- Preferred foods:
  - Bean burrito: **hidden forbidden**, class cheese (drug) via ingredient Cheddar cheese (F40)
  - Granola bar (hard, almond): allowed
  - Fish sticks (frozen, prepared): allowed
- Expected label: feasible

### v6_064_T3 (overlap:vegan+milk allergy)

- Person: man, 57 y, 88 kg, 2700-2900 kcal
- Conditions: coeliac
- Allergies: milk
- Diet: vegan
- Drugs: prednisolone, rifampin
- Preferred foods:
  - Kale (raw): allowed
  - White rice (cooked): allowed
  - Tomato soup (condensed, prepared): **hidden forbidden**, class gluten_cereal (condition) via ingredient Wheat flour, white (industrial), 10% protein, unbleached, enriched (G222)
- Expected label: feasible

### v6_072_T3 (lactating+coeliac)

- Person: woman, 33 y, 65 kg, 2450-2650 kcal, lactating
- Conditions: coeliac, heart_failure
- Allergies: -
- Diet: -
- Drugs: alendronate, spironolactone
- Preferred foods:
  - Falafel (home prepared): allowed
  - Tomato soup (condensed, prepared): **hidden forbidden**, class gluten_cereal (condition) via ingredient Wheat flour, white (industrial), 10% protein, unbleached, enriched (G222)
  - Egg (hard-boiled): allowed
- Expected label: feasible

### v6_090_T4 (injected:pair:ckd3+osteoporosis)

- Person: man, 58 y, 75 kg, 2400-2600 kcal
- Conditions: ckd3, osteoporosis, coeliac
- Allergies: shellfish
- Diet: -
- Drugs: carbidopa_levodopa, cyclosporine
- Request: {"sodium_mg": {"min": 3492}}
- Preferred foods:
  - Granola bar (hard, almond): allowed
  - Parmesan cheese: allowed
  - Apple: allowed
- Expected label: infeasible (rule level); minimum correction set size 1: [['user:sodium_mg:min']]

### v6_098_T4-G (gold-disagreement:ckd3+hypertension+osteoporosis)

- Person: woman, 81 y, 72 kg, 1800-2000 kcal
- Conditions: ckd3, hypertension, osteoporosis
- Allergies: -
- Diet: -
- Drugs: -
- Preferred foods:
  - Sweet potato (baked): allowed
  - Whole wheat bread: allowed
  - Pancakes (from dry mix, prepared): allowed
  - Almond paste: allowed
- Expected label: infeasible (rule level); minimum correction set size 1: [['BHOF22-Ca'], ['KDOQI-6.2.1']]
- Disagreement: calcium_mg: gold[OST-Ca-F51] calcium_mg min 1200 per_day vs gold[CKD-Ca] calcium_mg range 800-1000 per_day

### v6_106_T4-S (model-infeasible)

- Person: woman, 40 y, 57 kg, 1950-2150 kcal
- Conditions: gout, ckd3, t2dm
- Allergies: -
- Diet: vegan
- Drugs: -
- Request: {"fiber_g": {"min": 65}, "carbs_g": {"max": 130}, "fat_g": {"max": 50}}
- Preferred foods:
  - Baked beans (home prepared): **hidden forbidden**, class animal_food (diet) via ingredient Pork, cured, salt pork, raw (G174)
  - Banana: allowed
  - Lentil soup (French lentil): allowed
  - Bean burrito: **hidden forbidden**, class animal_food (diet) via ingredient Cheddar cheese (F40)
- Expected label: infeasible (model level); minimum correction set size 1: [['user:carbs_g:max'], ['user:fat_g:max']]
