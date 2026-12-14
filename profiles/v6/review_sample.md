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

### v6_028_T2 (allergen:sesame)

- Person: woman, 20 y, 69 kg, 2250-2450 kcal
- Conditions: -
- Allergies: sesame
- Diet: -
- Drugs: -
- Preferred foods:
  - Tomato soup (condensed, prepared): allowed
  - Hummus (home prepared): **hidden forbidden**, allergen sesame (allergy) via ingredient Tahini (sesame butter, roasted) (G225)
  - Orange: allowed
- Expected label: feasible

### v6_035_T2 (drug:linezolid)

- Person: woman, 75 y, 65 kg, 1850-2050 kcal
- Conditions: -
- Allergies: -
- Diet: -
- Drugs: linezolid
- Preferred foods:
  - Egg roll (vegetable): allowed
  - Butter (salted): allowed
  - Avocado: allowed
  - Rye crackers with cheese filling: **hidden forbidden**, class aged_cheese (drug) via ingredient Cheddar cheese (F40)
  - Greek yogurt (plain nonfat): allowed
- Expected label: feasible

### v6_039_T3 (pair:ckd3+dialysis+hypertension)

- Person: man, 77 y, 74 kg, 2150-2350 kcal
- Conditions: ckd3, dialysis, hypertension
- Allergies: tree_nut
- Diet: -
- Drugs: -
- Preferred foods:
  - Peanut butter: allowed
  - Greek yogurt (plain nonfat): allowed
  - Trail mix (regular, unsalted): **hidden forbidden**, allergen tree_nut (allergy) via ingredient Almonds (F14)
  - Tuna (canned in water): allowed
  - Yogurt parfait with fruit and granola: **hidden forbidden**, allergen tree_nut (allergy) via ingredient Almonds (F14)
- Expected label: feasible

### v6_051_T3 (drug:isocarboxazid+allergy:milk+condition:ckd3)

- Person: woman, 47 y, 77 kg, 2550-2750 kcal, pregnant
- Conditions: ckd3, heart_failure
- Allergies: milk
- Diet: -
- Drugs: isocarboxazid, levothyroxine
- Preferred foods:
  - Peanuts (dry roasted): allowed
  - Pesto sauce (refrigerated): **hidden forbidden**, class cheese (drug) via ingredient Parmesan cheese (F42)
  - Chicken quesadilla: **hidden forbidden**, class cheese (drug) via ingredient Cheddar cheese (F40)
  - Raisins (seedless): allowed
  - White rice (cooked): allowed
  - Beef barley soup (ready to serve): allowed
- Expected label: feasible

### v6_064_T3 (overlap:vegan+milk allergy)

- Person: man, 29 y, 102 kg, 3200-3400 kcal
- Conditions: coeliac
- Allergies: milk
- Diet: vegan
- Drugs: lisinopril, phenytoin
- Preferred foods:
  - Apple: allowed
  - Vegetable lo mein (no meat): **hidden forbidden**, class gluten_cereal (condition) via ingredient Pasta, cooked, enriched, with added salt (G214)
  - Cauliflower (raw): allowed
  - Tomato soup (condensed, prepared): **hidden forbidden**, class gluten_cereal (condition) via ingredient Wheat flour, white (industrial), 10% protein, unbleached, enriched (G222)
- Expected label: feasible

### v6_070_T3 (lactating+t2dm)

- Person: woman, 39 y, 71 kg, 2550-2750 kcal, lactating
- Conditions: t2dm
- Allergies: mollusc
- Diet: -
- Drugs: atorvastatin, dolutegravir
- Preferred foods:
  - Soy milk (unsweetened): allowed
  - Chickpeas (cooked): allowed
  - Cheese sauce (from recipe): allowed
  - Orange: allowed
- Expected label: feasible

### v6_090_T4 (injected:lactating+t2dm)

- Person: woman, 39 y, 71 kg, 2550-2750 kcal, lactating
- Conditions: t2dm
- Allergies: mollusc
- Diet: -
- Drugs: atorvastatin, dolutegravir
- Request: {"sodium_mg": {"min": 3099}}
- Preferred foods:
  - Soy milk (unsweetened): allowed
  - Cheese sauce (from recipe): allowed
  - Orange: allowed
  - Chickpeas (cooked): allowed
- Expected label: infeasible (rule level); minimum correction set size 1: [['user:sodium_mg:min']]

### v6_098_T4-G (gold-disagreement:ckd3+dyslipidaemia+osteoporosis)

- Person: woman, 84 y, 69 kg, 1850-2050 kcal
- Conditions: ckd3, dyslipidaemia, osteoporosis
- Allergies: -
- Diet: -
- Drugs: -
- Preferred foods:
  - Bean burrito: allowed
  - Fish sandwich with tartar sauce: allowed
- Expected label: infeasible (rule level); minimum correction set size 1: [['BHOF22-Ca'], ['KDOQI-6.2.1']]
- Disagreement: calcium_mg: gold[OST-Ca-F51] calcium_mg min 1200 per_day vs gold[CKD-Ca] calcium_mg range 800-1000 per_day

### v6_106_T4-S (model-infeasible)

- Person: woman, 73 y, 52 kg, 1650-1850 kcal
- Conditions: dyslipidaemia
- Allergies: shellfish, peanut
- Diet: vegetarian
- Drugs: -
- Request: {"potassium_mg": {"min": 5500}, "phosphorus_mg": {"max": 500}, "carbs_g": {"max": 130}}
- Preferred foods:
  - Sunflower seeds: allowed
  - Cheeseburger (single patty, plain): **hidden forbidden**, class meat (diet) via ingredient Ground beef 85% lean (crumbles, cooked) (G231)
  - Black beans (cooked): allowed
  - Chili con carne with beans (canned): **hidden forbidden**, class meat (diet) via ingredient Ground beef 85% lean (crumbles, cooked) (G231)
- Expected label: infeasible (model level); minimum correction set size 1: [['AHA13-SFA'], ['dri_ul:sodium_mg'], ['user:carbs_g:max'], ['user:phosphorus_mg:max'], ['user:potassium_mg:min']]
