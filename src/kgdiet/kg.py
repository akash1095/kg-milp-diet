"""Diet KG backends.

``KG`` is the in-memory property graph built from ``data/*.csv`` (the source of
truth). ``kgdiet.neo4j_kg.Neo4jKG`` runs the same queries against Neo4j. Both
share ``BaseKG``; each ``q_*`` method mirrors one Cypher template in
``cypher/templates.cypher`` and returns identical rows on either backend. Every
returned row carries the KG path that produced it (used later as constraint
provenance). Use ``open_kg()`` to get the configured backend.
"""
from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_DATA_DIR = Path(__file__).resolve().parents[2] / "data"

NUTRIENT_COLUMNS = [
    "energy_kcal", "protein_g", "carbs_g", "fat_g", "sat_fat_g", "fiber_g",
    "sugar_g", "sodium_mg", "potassium_mg", "phosphorus_mg", "calcium_mg",
    "iron_mg", "vitamin_k_ug", "vitamin_d_ug", "zinc_mg",
]


@dataclass
class Edge:
    type: str
    src: str
    dst: str
    props: dict = field(default_factory=dict)
    seq: int = 0  # load order; Neo4j stores it so both backends return rows in the same order


def _read(path: Path) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as fh:
        return [{k: (v.strip() if isinstance(v, str) else v) for k, v in row.items()}
                for row in csv.DictReader(fh)]


def _num(value: str | None) -> float | None:
    return float(value) if value not in (None, "") else None


class BaseKG:
    """Shared interface. Nodes are keyed by ids with a label prefix, e.g. ``Food:F01``.

    ``nodes`` maps id -> {"label", "key", **props} for every node; subclasses
    fill it and implement the edge queries.
    """

    def __init__(self) -> None:
        self.nodes: dict[str, dict] = {}
        self.name_keywords: dict[tuple, list[str]] = {}    # (target_type, target_id) -> words (data/name_keywords.csv)

    def name_hit(self, target: tuple, food_name: str) -> bool:
        """True if the food name starts a word with a keyword of the class or allergen (name_filter baseline, and v6 profiles)."""
        n = food_name.lower()
        return any(re.search(r"\b" + re.escape(k), n) for k in self.name_keywords.get(target, []))

    def out(self, nid: str, etype: str) -> list[Edge]:
        raise NotImplementedError

    def food_nutrients(self, food: str) -> dict[str, float]:
        raise NotImplementedError

    # ---------------------------------------------------------------- helpers
    def ids(self, label: str) -> list[str]:
        return [nid for nid, n in self.nodes.items() if n["label"] == label]

    def name(self, nid: str) -> str:
        return self.nodes[nid].get("name", nid)

    def resolve(self, label: str, text: str) -> str | None:
        """Map a user word (id, name or alias) to a node id of ``label``."""
        t = _norm(text)
        for nid in self.ids(label):
            n = self.nodes[nid]
            names = {_norm(n["key"]), _norm(str(n.get("name", "")))}
            names |= {_norm(a) for a in n.get("aliases", [])}
            if t in names:
                return nid
        return None

    def food_class(self, food: str) -> str:
        return self.out(food, "IS_A")[0].dst

    def containing(self, foods: list[str]) -> dict[str, list[list[str]]]:
        """Composite foods that contain each food through HAS_INGREDIENT*1.., as chains
        [food, ..., composite], shortest first then load order."""
        raise NotImplementedError

    def with_composites(self, rows: list[dict], hierarchy: bool) -> list[dict]:
        """Add a row for every composite that contains an excluded food (M2-M4 through
        HAS_INGREDIENT*0..). Off when ``hierarchy`` is False (direct tags only)."""
        if not hierarchy:
            return rows
        chains = self.containing(sorted({r["food"] for r in rows}))
        out: list[dict] = []
        for r in rows:
            out.append(r)
            for chain in chains.get(r["food"], []):
                hops: list[str] = []
                for node in chain[1:]:
                    hops += ["HAS_INGREDIENT(inv)", node]
                out.append({**r, "food": chain[-1], "ingredient": r["food"], "path": r["path"] + hops})
        return out

    def q_life_stage(self, sex: str, age: int, state: str = "") -> str | None:
        """DRI group for sex, age and physiological state ("" | "pregnant" | "lactating")."""
        for nid in self.ids("LifeStage"):
            n = self.nodes[nid]
            if (n["sex"] == sex.upper()[0] and n["age_min"] <= age <= n["age_max"]
                    and (n.get("state") or "") == (state or "")):
                return nid
        return None


class KG(BaseKG):
    """In-memory backend, built from the CSV tables."""

    def __init__(self) -> None:
        super().__init__()
        self.out_edges: dict[str, list[Edge]] = defaultdict(list)
        self.in_edges: dict[str, list[Edge]] = defaultdict(list)
        self._seq = 0

    # ------------------------------------------------------------------ build
    def add_node(self, label: str, key: str, **props) -> str:
        nid = f"{label}:{key}"
        self.nodes[nid] = {"label": label, "key": key, **props}
        return nid

    def add_edge(self, etype: str, src: str, dst: str, **props) -> None:
        if src not in self.nodes or dst not in self.nodes:
            raise KeyError(f"{etype}: unknown node {src if src not in self.nodes else dst}")
        self._seq += 1
        edge = Edge(etype, src, dst, props, self._seq)
        self.out_edges[src].append(edge)
        self.in_edges[dst].append(edge)

    @classmethod
    def load(cls, data_dir: str | Path = DEFAULT_DATA_DIR) -> "KG":
        d = Path(data_dir)
        kg = cls()
        for r in _read(d / "nutrients.csv"):
            kg.add_node("Nutrient", r["nutrient_id"], name=r["name"], unit=r["unit"],
                        kcal_per_g=_num(r["kcal_per_g"]))
        for r in _read(d / "food_classes.csv"):
            kg.add_node("FoodClass", r["class_id"], name=r["label"])
        for r in _read(d / "food_classes.csv"):
            if r["parent"]:
                kg.add_edge("SUBCLASS_OF", f"FoodClass:{r['class_id']}", f"FoodClass:{r['parent']}")
        for r in _read(d / "allergens.csv"):
            kg.add_node("Allergen", r["allergen_id"], name=r["label"], list=r["list"],
                        aliases=_aliases(r))
        for r in _read(d / "allergens.csv"):
            if r["parent"]:
                kg.add_edge("SUBCLASS_OF", f"Allergen:{r['allergen_id']}", f"Allergen:{r['parent']}")
        for r in _read(d / "meal_slots.csv"):
            kg.add_node("MealSlot", r["slot_id"], name=r["label"], code=r["code"],
                        kcal_share_min=float(r["kcal_share_min"]),
                        kcal_share_max=float(r["kcal_share_max"]))
        code_to_slot = {n["code"]: nid for nid, n in kg.nodes.items() if n["label"] == "MealSlot"}
        for r in _read(d / "foods.csv"):
            fid = kg.add_node("Food", r["food_id"], name=r["name"], fdc_id=r["fdc_id"],
                              serving_g=float(r["serving_g"]),
                              max_servings=int(r["max_servings"]),
                              price_per_100g=_num(r["price_per_100g"]))
            kg.add_edge("IS_A", fid, f"FoodClass:{r['class']}")
            for a in filter(None, r["allergens"].split("|")):
                kg.add_edge("HAS_ALLERGEN", fid, f"Allergen:{a}", confidence="declared")
            for code in filter(None, r["meal_slots"].split("|")):
                kg.add_edge("SUITABLE_FOR", fid, code_to_slot[code])
            for n in NUTRIENT_COLUMNS:
                if r.get(n) not in (None, ""):
                    kg.add_edge("CONTAINS", fid, f"Nutrient:{n}", amount_per_100g=float(r[n]))
        if (d / "food_ingredients.csv").exists():
            for r in _read(d / "food_ingredients.csv"):
                kg.add_edge("HAS_INGREDIENT", f"Food:{r['food_id']}", f"Food:{r['ingredient_id']}",
                            source=r["source"], status=r["status"])
        for r in _read(d / "substitutes.csv"):
            kg.add_edge("SUBSTITUTE_FOR", f"Food:{r['substitute_id']}", f"Food:{r['food_id']}",
                        similarity=float(r["similarity"]))
        for r in _read(d / "life_stages.csv"):
            kg.add_node("LifeStage", r["stage_id"], name=_stage_name(r), sex=r["sex"],
                        age_min=int(r["age_min"]), age_max=int(r["age_max"]), state=r.get("state", ""))
        for r in _read(d / "dri.csv"):
            kg.add_edge("DRI", f"LifeStage:{r['stage_id']}", f"Nutrient:{r['nutrient_id']}",
                        rda=_num(r["rda"]), ul=_num(r["ul"]), source=r["source"],
                        status=r["status"])
        for r in _read(d / "conditions.csv"):
            kg.add_node("Condition", r["condition_id"], name=r["label"], icd10=r["icd10"],
                        aliases=_aliases(r))
        for r in _read(d / "condition_rules.csv"):
            props = dict(rule_id=r["rule_id"], statement_id=r.get("statement_id") or r["rule_id"],
                         source=r["source"], statement=r["statement"],
                         quote=r["quote"], url=r["url"], status=r["status"],
                         only_if=[f"Condition:{c}" for c in _split(r["only_if"])],
                         except_if=[f"Condition:{c}" for c in _split(r["except_if"])])
            if r["rule_type"] == "ADVISES":  # qualitative: kept as advice, never compiled
                kg.add_edge("ADVISES", f"Condition:{r['condition_id']}",
                            f"Nutrient:{r['nutrient_id']}", **props)
                continue
            props.update(unit=r["unit"], basis=r["basis"])
            props["max" if r["rule_type"] == "LIMITS" else "min"] = float(r["value"])
            kg.add_edge(r["rule_type"], f"Condition:{r['condition_id']}",
                        f"Nutrient:{r['nutrient_id']}", **props)
        if (d / "condition_exclusions.csv").exists():   # a condition forbids a food class (M3)
            for r in _read(d / "condition_exclusions.csv"):
                kg.add_edge("FORBIDS", f"Condition:{r['condition_id']}", f"FoodClass:{r['forbids_class']}",
                            rule_id=r["rule_id"], statement_id=r.get("statement_id") or r["rule_id"],
                            source=r["source"], statement=r["statement"], quote=r["quote"], url=r["url"],
                            status=r["status"])
        for r in _read(d / "drugs.csv"):
            kg.add_node("Drug", r["drug_id"], name=r["label"], code=r["code"], aliases=_aliases(r))
        for r in _read(d / "drug_rules.csv"):
            common = dict(rule_id=r["rule_id"], statement_id=r.get("statement_id") or r["rule_id"],
                          source=r["source"], statement=r["statement"],
                          quote=r["quote"], url=r["url"], status=r["status"])
            if r["rule_type"] == "STABLE":
                kg.add_edge("STABLE", f"Drug:{r['drug_id']}", f"Nutrient:{r['target']}",
                            lo=float(r["lo"]), hi=float(r["hi"]), unit=r["unit"], **common)
            elif r["rule_type"] == "AVOID":
                kg.add_edge("AVOID", f"Drug:{r['drug_id']}", f"FoodClass:{r['target']}",
                            severity=r["severity"] or "high", **common)
            elif r["rule_type"] == "ADVISES":   # qualitative: kept as advice, never compiled
                if f"Nutrient:{r['target']}" in kg.nodes:
                    kg.add_edge("ADVISES", f"Drug:{r['drug_id']}", f"Nutrient:{r['target']}", **common)
                else:   # timing advice about a food class (e.g. "take on an empty stomach"): not a food exclusion
                    kg.add_edge("ADVISES_TIMING", f"Drug:{r['drug_id']}", f"FoodClass:{r['target']}",
                                lo=_num(r["lo"]), hi=_num(r["hi"]), unit=r["unit"], **common)
        if (d / "name_keywords.csv").exists():
            for r in _read(d / "name_keywords.csv"):
                kg.name_keywords.setdefault((r["target_type"], r["target_id"]), []).append(r["keyword"].lower())
        for r in _read(d / "diets.csv"):
            kg.add_node("DietPattern", r["diet_id"], name=r["label"], aliases=_aliases(r))
        for r in _read(d / "diet_rules.csv"):
            kg.add_edge("FORBIDS", f"DietPattern:{r['diet_id']}", f"FoodClass:{r['forbids_class']}",
                        source=r["source"], status=r["status"], statement=r.get("statement", ""),
                        quote=r.get("quote", ""), url=r.get("url", ""))
        return kg

    # ---------------------------------------------------------------- helpers
    def out(self, nid: str, etype: str) -> list[Edge]:
        return [e for e in self.out_edges[nid] if e.type == etype]

    def inc(self, nid: str, etype: str) -> list[Edge]:
        return [e for e in self.in_edges[nid] if e.type == etype]

    def descendants(self, nid: str, max_depth: int | None = None) -> dict[str, list[str]]:
        """Nodes reachable by walking SUBCLASS_OF backwards (``*0..max_depth``), with paths."""
        paths = {nid: [nid]}
        frontier = [nid]
        depth = 0
        while frontier and (max_depth is None or depth < max_depth):
            nxt = []
            for cur in frontier:
                for e in self.inc(cur, "SUBCLASS_OF"):
                    if e.src not in paths:
                        paths[e.src] = paths[cur] + [e.src]
                        nxt.append(e.src)
            frontier, depth = nxt, depth + 1
        return paths

    def food_nutrients(self, food: str) -> dict[str, float]:
        return {e.dst.split(":", 1)[1]: e.props["amount_per_100g"] for e in self.out(food, "CONTAINS")}

    def containing(self, foods: list[str]) -> dict[str, list[list[str]]]:
        out: dict[str, list[list[str]]] = {}
        for f in foods:
            found: list[tuple[int, tuple, list[str]]] = []
            frontier = [([f], ())]
            seen = {f}
            while frontier:
                nxt = []
                for chain, seqs in frontier:
                    for e in self.inc(chain[-1], "HAS_INGREDIENT"):
                        if e.src not in seen:
                            seen.add(e.src)
                            item = (chain + [e.src], seqs + (e.seq,))
                            found.append((len(item[0]), item[1], item[0]))
                            nxt.append(item)
                frontier = nxt
            if found:
                out[f] = [c for _, _, c in sorted(found)]
        return out

    # ------------------------------------------------- queries (Cypher mirrors)
    def q_allergen_foods(self, allergies: list[str], hierarchy: bool = True) -> list[dict]:
        """M2: (a)<-[:SUBCLASS_OF*0..]-(sub)<-[:HAS_ALLERGEN]-(f)."""
        rows = []
        for a in allergies:
            for sub, path in self.descendants(a, None if hierarchy else 0).items():
                for e in self.inc(sub, "HAS_ALLERGEN"):
                    rows.append(allergen_row(a, sub, path, e.src))
        return self.with_composites(rows, hierarchy)

    def _class_foods(self, cls: str, hierarchy: bool) -> list[tuple[str, list[str]]]:
        out = []
        for sub, path in self.descendants(cls, None if hierarchy else 0).items():
            for e in self.inc(sub, "IS_A"):
                out.append((e.src, path))
        return out

    def q_diet_forbidden_foods(self, diets: list[str], hierarchy: bool = True) -> list[dict]:
        """M3: (u)-[:FOLLOWS]->(p)-[:FORBIDS]->(k)<-[:SUBCLASS_OF*0..]-()<-[:IS_A]-(f)."""
        rows = []
        for p in diets:
            for e in self.out(p, "FORBIDS"):
                for food, path in self._class_foods(e.dst, hierarchy):
                    rows.append(diet_row(p, e.dst, e.props, path, food))
        return self.with_composites(rows, hierarchy)

    def q_drug_avoid_foods(self, drugs: list[str], hierarchy: bool = True) -> list[dict]:
        """M4: (u)-[:TAKES]->(d)-[r:AVOID]->(k)<-[:SUBCLASS_OF*0..]-()<-[:IS_A]-(f)."""
        rows = []
        for d in drugs:
            for e in self.out(d, "AVOID"):
                for food, path in self._class_foods(e.dst, hierarchy):
                    rows.append(drug_avoid_row(d, e.dst, e.props, path, food))
        return self.with_composites(rows, hierarchy)

    def q_condition_forbidden_foods(self, conditions: list[str], hierarchy: bool = True) -> list[dict]:
        """M3 (condition owner): (u)-[:HAS_CONDITION]->(c)-[:FORBIDS]->(k)<-[:SUBCLASS_OF*0..]-()<-[:IS_A]-(f)."""
        rows = []
        for c in conditions:
            for e in self.out(c, "FORBIDS"):
                for food, path in self._class_foods(e.dst, hierarchy):
                    rows.append(condition_forbid_row(c, e.dst, e.props, path, food))
        return self.with_composites(rows, hierarchy)

    def q_drug_advice(self, drugs: list[str]) -> list[dict]:
        """(u)-[:TAKES]->(d)-[r:ADVISES|ADVISES_TIMING]->(n): advice, recorded, never compiled.

        ``nutrient`` holds the target node: a nutrient, or a food class for timing advice.
        """
        return [{"owner": d, "nutrient": e.dst, **e.props, "path": ["User", "TAKES", d, e.type, e.dst]}
                for d in drugs
                for e in sorted([*self.out(d, "ADVISES"), *self.out(d, "ADVISES_TIMING")], key=lambda e: e.seq)]

    def q_condition_rules(self, conditions: list[str], context: bool = True) -> list[dict]:
        """M5-M7: (u)-[:HAS_CONDITION]->(c)-[r:LIMITS|REQUIRES|ADVISES]->(n).

        Rule context (only_if / except_if) is checked against the user's other
        conditions. Each row says whether the rule is active; suspended rows are
        kept so explanations can say why a rule was not applied. With
        ``context=False`` every rule is active (a flat rule table).
        """
        return [condition_row(c, e.type, e.dst, e.props, conditions, context)
                for c in conditions for e in self.out_edges[c] if e.type in RULE_TYPES]

    def q_drug_stable(self, drugs: list[str]) -> list[dict]:
        """M8: (u)-[:TAKES]->(d)-[r:STABLE]->(n)."""
        return [drug_stable_row(d, e.dst, e.props) for d in drugs for e in self.out(d, "STABLE")]

    def q_dri(self, stage: str) -> list[dict]:
        """M9/M10: (u)-[:IN_GROUP]->(g)-[r:DRI]->(n)."""
        return [dri_row(stage, e.dst, e.props) for e in self.out(stage, "DRI")]

    def q_meal_slots(self) -> dict[str, dict]:
        """M11: MealSlot shares + (f)-[:SUITABLE_FOR]->(m)."""
        return {m: {"share_min": self.nodes[m]["kcal_share_min"],
                    "share_max": self.nodes[m]["kcal_share_max"],
                    "foods": {e.src for e in self.inc(m, "SUITABLE_FOR")}}
                for m in self.ids("MealSlot")}

    def q_substitutes(self, food: str) -> list[dict]:
        """M12: (g)-[s:SUBSTITUTE_FOR]->(f)."""
        return sorted(({"food": e.src, "similarity": e.props["similarity"]}
                       for e in self.inc(food, "SUBSTITUTE_FOR")),
                      key=lambda r: -r["similarity"])

    def stats(self) -> dict:
        labels: dict[str, int] = defaultdict(int)
        etypes: dict[str, int] = defaultdict(int)
        for n in self.nodes.values():
            labels[n["label"]] += 1
        for edges in self.out_edges.values():
            for e in edges:
                etypes[e.type] += 1
        return {"nodes": dict(labels), "edges": dict(etypes)}


# ------------------------------------------------ query rows (both backends)
RULE_TYPES = ("LIMITS", "REQUIRES", "TARGETS", "ADVISES")


def allergen_row(allergen: str, via: str, chain: list[str], food: str) -> dict:
    return {"food": food, "reason": allergen, "via": via,
            "path": ["User", "HAS_ALLERGY", allergen] + _hops(chain, "SUBCLASS_OF")
            + ["HAS_ALLERGEN(inv)", food],
            "source": "user allergy + allergen hierarchy"}


def diet_row(diet: str, cls: str, props: dict, chain: list[str], food: str) -> dict:
    return {"food": food, "reason": diet, "via": cls,
            "path": ["User", "FOLLOWS", diet, "FORBIDS"] + _hops(chain, "SUBCLASS_OF")
            + ["IS_A(inv)", food],
            "source": props.get("source", "")}


def condition_forbid_row(cond: str, cls: str, props: dict, chain: list[str], food: str) -> dict:
    return {"food": food, "reason": cond, "via": cls,
            "path": ["User", "HAS_CONDITION", cond, "FORBIDS"] + _hops(chain, "SUBCLASS_OF")
            + ["IS_A(inv)", food],
            "source": props.get("source", ""), "rule_id": props.get("rule_id", ""),
            "statement_id": props.get("statement_id", ""), "statement": props.get("statement", "")}


def drug_avoid_row(drug: str, cls: str, props: dict, chain: list[str], food: str) -> dict:
    return {"food": food, "reason": drug, "via": cls,
            "severity": props.get("severity", "high"),
            "path": ["User", "TAKES", drug, "AVOID"] + _hops(chain, "SUBCLASS_OF")
            + ["IS_A(inv)", food],
            "source": props.get("source", "")}


def condition_row(cond: str, etype: str, nutrient: str, props: dict, conditions: list[str],
                  context: bool) -> dict:
    have = set(conditions)
    missing = [x for x in props.get("only_if", []) if x not in have]
    blocked = [x for x in props.get("except_if", []) if x in have]
    active = not context or (not missing and not blocked)
    path = ["User", "HAS_CONDITION", cond, etype, nutrient]
    if context and props.get("only_if"):
        path += ["ONLY_IF", *props["only_if"]]
    return {"rule_type": etype, "owner": cond, "nutrient": nutrient, **props,
            "active": active, "missing": missing, "blocked": blocked, "path": path}


def drug_stable_row(drug: str, nutrient: str, props: dict) -> dict:
    return {"owner": drug, "nutrient": nutrient, **props,
            "path": ["User", "TAKES", drug, "STABLE", nutrient]}


def dri_row(stage: str, nutrient: str, props: dict) -> dict:
    return {"owner": stage, "nutrient": nutrient, **props,
            "path": ["User", "IN_GROUP", stage, "DRI", nutrient]}


# ------------------------------------------------------------------ backends
def open_kg(backend: str | None = None, data_dir: str | Path | None = None, **neo4j_kwargs) -> BaseKG:
    """Return the configured KG backend: ``neo4j`` (default) or ``memory``.

    The backend comes from the argument, then ``KGDIET_BACKEND``, then ``neo4j``.
    ``data_dir`` is only read by the memory backend; load Neo4j with ``kgdiet neo4j-load``.
    """
    from .neo4j_kg import env
    backend = (backend or env("KGDIET_BACKEND") or "neo4j").lower()
    if backend == "memory":
        return KG.load(data_dir or DEFAULT_DATA_DIR)
    if backend == "neo4j":
        from .neo4j_kg import Neo4jKG
        return Neo4jKG(**neo4j_kwargs)
    raise ValueError(f"unknown KG backend {backend!r} (use neo4j or memory)")


def _stage_name(r: dict) -> str:
    who = "women" if r["sex"] == "F" else "men"
    top = "+" if int(r["age_max"]) >= 120 else f"-{r['age_max']}"
    state = f", {r['state']}" if r.get("state") else ""
    return f"DRI group ({who} {r['age_min']}{top}{state})"


def _norm(text: str) -> str:
    return " ".join(text.strip().lower().replace("-", " ").replace("_", " ").split())


def _split(value: str | None) -> list[str]:
    return [v.strip() for v in (value or "").split("|") if v.strip()]


def _aliases(row: dict) -> list[str]:
    return [a.strip() for a in (row.get("aliases") or "").split("|") if a.strip()]


def _hops(chain: list[str], etype: str) -> list[str]:
    """Render a class chain top->down as alternating node / inverse edge labels."""
    out: list[str] = []
    for i, node in enumerate(chain):
        if i:
            out.append(f"{etype}(inv)")
        out.append(node)
    return out[1:] if len(out) > 1 else []
