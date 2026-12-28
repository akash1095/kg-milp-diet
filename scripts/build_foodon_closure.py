"""Pre-compute FoodOn superclasses for every mapped food (data/gold/foodon_closure.csv).

    pip install rdflib
    python scripts/build_foodon_closure.py --owl data/foodkg/foodon_2018-11-01.owl

The gold checker (src/kgdiet/verify.py) reads only the CSV, so evaluation does
not depend on rdflib. Superclasses follow named rdfs:subClassOf links only.
"""
from __future__ import annotations

import argparse
import csv
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OBO = "http://purl.obolibrary.org/obo/"


def main() -> None:
    import rdflib
    from rdflib.namespace import RDFS
    ap = argparse.ArgumentParser()
    ap.add_argument("--owl", default=str(ROOT / "data" / "foodkg" / "foodon_2018-11-01.owl"))
    args = ap.parse_args()
    g = rdflib.Graph()
    g.parse(args.owl)
    label = {str(s): str(o) for s, o in g.subject_objects(RDFS.label)}
    parents: dict[str, set[str]] = {}
    for s, o in g.subject_objects(RDFS.subClassOf):
        if isinstance(o, rdflib.URIRef):
            parents.setdefault(str(s), set()).add(str(o))

    def ancestors(c: str) -> set[str]:
        seen, stack = {c}, [c]
        while stack:
            for p in parents.get(stack.pop(), ()):
                if p not in seen:
                    seen.add(p)
                    stack.append(p)
        return seen

    rows = []
    with open(ROOT / "data" / "foodon_map.csv", newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            if not r["foodon_id"]:
                continue
            cid = OBO + r["foodon_id"]
            if cid not in label:
                raise SystemExit(f"{r['food_id']}: {r['foodon_id']} not in the ontology")
            for a in sorted(ancestors(cid)):
                if a.startswith(OBO):
                    rows.append({"food_id": r["food_id"], "foodon_id": r["foodon_id"],
                                 "ancestor_id": a[len(OBO):], "ancestor_label": label.get(a, "")})
    out = ROOT / "data" / "gold" / "foodon_closure.csv"
    with open(out, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["food_id", "foodon_id", "ancestor_id", "ancestor_label"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} rows -> {out}")


if __name__ == "__main__":
    main()
