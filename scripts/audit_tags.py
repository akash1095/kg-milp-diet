"""Audit the food tags: do the KG tables and the FoodOn gold exclude the same foods?

For every allergy, diet and condition owner in data/gold/foodon_rules.csv, compare
  legacy    exclusions from the KG tables (allergen tags + class tree + ingredient closure)
  external  exclusions from FoodOn (foodon_map + foodon_closure + foodon_rules)
A food in one set but not the other is a tagging or mapping error on one side (or a real
disagreement between the two sources). The list is the to-do list for the manual review.

Usage: python scripts/audit_tags.py [--show 40]
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kgdiet.verify import Gold  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--show", type=int, default=40)
    args = ap.parse_args()
    leg, ext = Gold(mode="legacy"), Gold(mode="external")
    owners = [(r["kind"], r["owner"]) for r in ext.foodon_rules if r["kind"] in ("allergy", "diet", "condition", "drug")]
    total = 0
    for kind, owner in owners:
        spec = SimpleNamespace(allergy_ids=[], diet_ids=[], drug_ids=[], condition_ids=[])
        getattr(spec, {"allergy": "allergy_ids", "diet": "diet_ids", "condition": "condition_ids", "drug": "drug_ids"}[kind]).append(
            f"{ {'allergy': 'Allergen', 'diet': 'DietPattern', 'condition': 'Condition', 'drug': 'Drug'}[kind] }:{owner}")
        a = {r.target for r in leg._exclusions_legacy(spec)}
        b = {r.target for r in ext._exclusions_external(spec)}
        only_kg, only_gold = sorted(a - b), sorted(b - a)
        total += len(only_kg) + len(only_gold)
        print(f"{kind:9s} {owner:12s} KG {len(a):3d}  FoodOn {len(b):3d}  only-KG {len(only_kg):2d}  only-FoodOn {len(only_gold):2d}")
        for tag, ids in (("only KG excludes", only_kg), ("only FoodOn excludes", only_gold)):
            for fid in ids[: args.show]:
                print(f"      {tag}: {fid} {leg.foods[fid]['name'][:60]}  [{leg.foods[fid]['class']}]")
    print(f"\nTotal disagreements: {total}")


if __name__ == "__main__":
    main()
