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

- Person: woman, 43 y, 70 kg, 2500-2700 kcal, lactating
- Conditions: -
- Allergies: -
- Diet: -
- Drugs: linezolid
- Preferred foods:
  - Lentils (cooked): allowed
  - Coleslaw: allowed
  - Pesto sauce (refrigerated): **hidden forbidden**, class aged_cheese (drug) via ingredient Parmesan cheese (F42)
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

- Person: woman, 62 y, 59 kg, 1800-2000 kcal
- Conditions: ckd3
- Allergies: milk
- Diet: -
- Drugs: isocarboxazid
- Preferred foods:
  - Egg roll (vegetable): allowed
  - Potato salad with egg: allowed
  - Walnuts: allowed
  - Pesto sauce (refrigerated): **hidden forbidden**, class cheese (drug) via ingredient Parmesan cheese (F42)
- Expected label: feasible

### v6_064_T3 (overlap:vegan+milk allergy)

- Person: woman, 36 y, 60 kg, 2000-2200 kcal
- Conditions: coeliac
- Allergies: milk
- Diet: vegan
- Drugs: lisinopril, atorvastatin
- Preferred foods:
  - Tofu (firm): allowed
  - Sweet potato (baked): allowed
  - Vegetable lo mein (no meat): **hidden forbidden**, class gluten_cereal (condition) via ingredient Pasta, cooked, enriched, with added salt (G214)
  - Almonds: allowed
  - Almond paste: allowed
  - Tomato soup (condensed, prepared): **hidden forbidden**, class gluten_cereal (condition) via ingredient Wheat flour, white (industrial), 10% protein, unbleached, enriched (G222)
- Expected label: feasible

### v6_072_T3 (lactating+coeliac)

- Person: woman, 27 y, 79 kg, 2750-2950 kcal, lactating
- Conditions: coeliac, prediabetes
- Allergies: -
- Diet: jain
- Drugs: orlistat, phenytoin
- Preferred foods:
  - Parmesan cheese: allowed
  - Almonds: allowed
  - Vegetable lo mein (no meat): **hidden forbidden**, class gluten_cereal (condition) via ingredient Pasta, cooked, enriched, with added salt (G214)
  - Bean burrito: **hidden forbidden**, class gluten_cereal (condition) via ingredient Wheat flour, white (industrial), 10% protein, unbleached, enriched (G222)
  - Strawberries: allowed
- Expected label: feasible

### v6_088_T4 (injected:pregnant+hypertension)

- Person: woman, 41 y, 65 kg, 2400-2600 kcal, pregnant
- Conditions: hypertension
- Allergies: -
- Diet: -
- Drugs: furosemide, phenytoin
- Request: {"sodium_mg": {"min": 3522}}
- Preferred foods:
  - Kale (raw): allowed
  - Walnuts: allowed
- Expected label: infeasible (rule level); minimum correction set size 1: [['user:sodium_mg:min']]

### v6_096_T4-G (gold-disagreement:ckd3+osteoporosis+t2dm)

- Person: woman, 64 y, 64 kg, 1850-2050 kcal
- Conditions: ckd3, osteoporosis, t2dm
- Allergies: shellfish
- Diet: -
- Drugs: -
- Preferred foods:
  - Beef barley soup (ready to serve): allowed
  - Avocado: allowed
  - Chicken tenders (breaded): allowed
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
  - Chia seeds: allowed
  - Baked beans (home prepared): **hidden forbidden**, class meat (diet) via ingredient Pork, cured, salt pork, raw (G174)
  - Tofu (firm): allowed
  - Chili con carne with beans (canned): **hidden forbidden**, class meat (diet) via ingredient Ground beef 85% lean (crumbles, cooked) (G231)
- Expected label: infeasible (model level); minimum correction set size 1: [['AHA13-SFA'], ['dri_ul:sodium_mg'], ['user:carbs_g:max'], ['user:phosphorus_mg:max'], ['user:potassium_mg:min']]
