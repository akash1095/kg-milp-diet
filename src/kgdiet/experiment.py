"""Ablation experiment: the same solver and food pool, different knowledge.

Systems (only the knowledge used changes; the solver and objective are fixed):
  nutrient_table   USDA-style nutrient table + literal allergen tags + DRI + energy band.
                   No hierarchy, no diet / condition / drug rules.
  flat_table       All rules, as a flat table: no hierarchy, no only_if / except_if.
  kg_no_hierarchy  Full KG rules, SUBCLASS_OF and HAS_INGREDIENT not followed.
  kg_no_context    Full KG with hierarchy, applicability (only_if / except_if) ignored.
  kg_full          The proposed method: all mapping rules M1-M12, with repair.
  strict_milp      kg_full without repair: an infeasible model returns no plan.

Every run is scored against both gold modes (legacy = same CSV sources as the KG, a
consistency check; external = FoodOn exclusions + the cited gold reference rule set).
The solver back end is a run option (highs, cbc, cpsat, jaya); the compiled model is the same.
"""
from __future__ import annotations

import csv
import json
import time
from dataclasses import replace
from pathlib import Path

from .compiler import CompileOptions, compile_spec, semantic_rule_set
from .kg import open_kg
from .model import SolveOptions, plan
from .progress import progress
from .spec import UserSpec
from .stats import bootstrap_ci, fmt_ci, fmt_p, holm, mcnemar_exact, wilcoxon
from .verify import Gold, rule_f1

SYSTEMS: dict[str, CompileOptions] = {
    "nutrient_table": CompileOptions(hierarchy=False, rule_context=False, clinical_rules=False,
                                     drug_rules=False, diet_rules=False),
    "flat_table": CompileOptions(hierarchy=False, rule_context=False),
    "kg_no_hierarchy": CompileOptions(hierarchy=False),
    "kg_no_context": CompileOptions(rule_context=False),
    "kg_full": CompileOptions(),
}
LADDER = list(SYSTEMS) + ["strict_milp"]
FAMILIES = ("allergy", "diet", "drug", "condition")


def load_profiles(folder: str | Path) -> list[dict]:
    """Profiles in a folder, or in its seed*/ subfolders."""
    root = Path(folder)
    files = sorted(root.glob("*.json")) or sorted(root.glob("seed*/*.json"))
    return [json.loads(p.read_text(encoding="utf-8")) for p in files]


_CACHE: dict = {}


def _gold(data_dir) -> tuple:
    if "gold" not in _CACHE:
        kw = {"data_dir": data_dir} if data_dir else {}
        _CACHE["gold"] = (Gold(mode="legacy", **kw), Gold(mode="external", **kw))
    return _CACHE["gold"]


def score(spec: UserSpec, servings: dict, intake: dict, gold_leg: Gold, gold_ext: Gold, applied: set | None) -> dict:
    row: dict = {}
    for tag, gold in (("leg", gold_leg), ("ext", gold_ext)):
        ev = gold.evaluate(spec, servings, intake)
        row[f"viol_{tag}"] = len(ev.semantic_violations)
        row[f"svr_{tag}"] = int(bool(ev.semantic_violations))
        for fam in FAMILIES:
            row[f"viol_{fam}_{tag}"] = ev.violation_families.count(fam)
        row[f"breach_{tag}"] = round(max(ev.breach), 4) if ev.breach else 0.0
        row[f"details_{tag}"] = " | ".join(ev.semantic_violations)
        if applied is not None:
            # the energy band is checked separately (energy_ok) and is never a gold rule: leave it out of F1
            def no_energy(rules: set) -> set:
                return {x for x in rules if not (len(x) > 1 and x[1] == "energy_kcal")}
            rf = rule_f1(no_energy(applied), no_energy(gold.gold_rule_set(spec)))
            row[f"rule_p_{tag}"], row[f"rule_r_{tag}"], row[f"rule_f1_{tag}"] = rf["precision"], rf["recall"], rf["f1"]
            if tag == "ext":
                row["missed_rules_ext"] = " | ".join(rf["missed_rules"])
        if tag == "ext":
            row["interim"] = ev.interim
            row["unverified_gold_rows"] = " | ".join(gold_ext.unverified_rows(spec))
        row["ul_violations"], row["energy_ok"] = len(ev.ul_violations), ev.energy_ok
        row["shortfall"], row["n_foods"] = ev.shortfall, ev.n_foods
    return row


def mcs_metrics(meta: dict, q: list[str]) -> dict:
    exp = [sorted(s) for s in meta.get("expected_mcs", [])]
    pref = [sorted(s) for s in meta.get("expected_mcs_preferred", [])]
    inj = [c["group"] for c in meta.get("injected_conflicts") or ([meta["injected_conflict"]] if meta.get("injected_conflict") else [])]
    return {
        "mcs_size": len(q) if q else 0,
        "mcs_expected_size": meta.get("mcs_size"),
        "mcs_exact": (sorted(q) in exp) if exp else None,
        "mcs_preferred": (sorted(q) in pref) if pref else None,
        "mcs_minimum": (len(q) == meta.get("mcs_size")) if exp else None,
        "injected_recall": all(g in q for g in inj) if inj else None,
        "n_injected": len(inj),
    }


def _one(task: tuple) -> dict:
    raw, name, data_dir, opts, backend, neo4j = task
    if "kg" not in _CACHE:  # once per worker process
        _CACHE["kg"] = open_kg(backend, data_dir, **neo4j)
    kg = _CACHE["kg"]
    gold_leg, gold_ext = _gold(data_dir)
    spec = UserSpec.from_dict(raw).resolve(kg)
    t0 = time.perf_counter()
    cm = compile_spec(kg, spec, SYSTEMS["kg_full" if name == "strict_milp" else name])
    compile_ms = round((time.perf_counter() - t0) * 1000, 2)
    o = replace(opts, repair=(name != "strict_milp"))
    p = plan(kg, cm, opts=o)
    flagged = p.status in ("infeasible", "infeasible_relaxed")
    row = {
        "seed": spec.meta.get("seed", ""), "profile": spec.id, "tier": spec.tier, "system": name,
        "expect_infeasible": spec.expect_infeasible, "infeasible_level": spec.infeasible_level,
        "status": p.status, "no_plan": p.status in ("no_plan", "error"),
        "planned": p.status in ("optimal", "infeasible_relaxed"),
        "flagged_infeasible": flagged, "detection_correct": flagged == spec.expect_infeasible,
        "conflict_level": p.conflict_level, "correction_set": " | ".join(p.correction_set),
        "n_relaxed_rows": len(p.relaxations),
    }
    row.update(score(spec, p.servings, p.intake, gold_leg, gold_ext, semantic_rule_set(cm)))
    row.update(mcs_metrics(spec.meta, p.correction_set) if p.status == "infeasible_relaxed" else mcs_metrics({}, []))
    row.update({
        "cost": round(p.cost, 3), "phi1": p.stage_values.get("phi1"), "phi2": p.stage_values.get("phi2"),
        "phi3": p.stage_values.get("phi3"), "gap3": p.stage_values.get("gap3"),
        "proven_optimal": p.proven_optimal, "proven1": p.stage_proven.get("s1"),
        "proven2": p.stage_proven.get("s2"), "proven3": p.stage_proven.get("s3"),
        "solve_ms": p.solve_ms, "solver": p.solver, "compile_ms": compile_ms,
        "n_vars": p.model_stats.get("vars"), "n_model_rows": p.model_stats.get("rows"),
        "n_suspended": len(cm.suspended), "n_advice": len(cm.advice),
        "n_exclusions": len(cm.exclusions), "n_rows": len(cm.bounds) + len(cm.ratios),
        "objective": o.objective, "delta": o.delta, "pref_weight": o.pref_weight,
        "servings": json.dumps({k.split(":", 1)[1]: v for k, v in sorted(p.servings.items())}),
    })
    return row


def run(profiles_dir: str | Path, out_dir: str | Path, systems: list[str] | None = None,
        data_dir: str | Path | None = None, opts: SolveOptions | None = None, jobs: int = 1,
        backend: str | None = None, neo4j: dict | None = None, profiles: list[dict] | None = None,
        tag: str = "runs") -> list[dict]:
    from concurrent.futures import ProcessPoolExecutor
    o = opts or SolveOptions(threads=1)
    systems = systems or LADDER
    profs = profiles if profiles is not None else load_profiles(profiles_dir)
    tasks = [(raw, name, str(data_dir) if data_dir else None, o, backend, neo4j or {})
             for raw in profs for name in systems]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    bar = progress(len(tasks), f"{tag} runs")
    if jobs > 1:
        with ProcessPoolExecutor(max_workers=jobs) as ex:
            for row in ex.map(_one, tasks, chunksize=2):
                rows.append(row)
                bar.update(1)
    else:
        for t in tasks:
            rows.append(_one(t))
            bar.update(1)
    bar.close()
    write_csv(rows, out / f"{tag}.csv")
    return rows


def write_csv(rows: list[dict], path: Path) -> None:
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def read_csv(path: str | Path) -> list[dict]:
    def conv(v: str):
        if v in ("True", "False"):
            return v == "True"
        if v == "":
            return None
        try:
            f = float(v)
            return int(f) if f.is_integer() and "." not in v else f
        except ValueError:
            return v
    with open(path, newline="", encoding="utf-8") as fh:
        return [{k: conv(v) for k, v in r.items()} for r in csv.DictReader(fh)]


# ---------------------------------------------------------------- summary
def _key(r: dict) -> tuple:
    return (r["seed"], r["profile"])


def summarize(rows: list[dict], gold: str = "ext", reference: str = "kg_full", n_boot: int = 10_000) -> str:
    """Main ladder table: SVR with bootstrap CI, Holm-adjusted exact McNemar vs the reference."""
    systems = [s for s in LADDER if any(r["system"] == s for r in rows)] + \
        sorted({r["system"] for r in rows} - set(LADDER))
    ref = {_key(r): r for r in rows if r["system"] == reference}
    svr = f"svr_{gold}"
    tiers = sorted({r["tier"] for r in rows if not r["expect_infeasible"]})
    pvals, table = {}, []
    for s in systems:
        rs = [r for r in rows if r["system"] == s]
        feas = [r for r in rs if not r["expect_infeasible"] and r["planned"]]
        np_ = [r for r in rs if not r["expect_infeasible"] and not r["planned"]]
        ci = bootstrap_ci([r[svr] for r in feas], n_boot=n_boot) if feas else (float("nan"),) * 3
        cells = {"System": s, "n": len(feas), f"SVR % [95% CI]": fmt_ci(ci)}
        for t in tiers:
            tr = [r for r in feas if r["tier"] == t]
            cells[f"SVR {t}"] = f"{sum(r[svr] for r in tr) / len(tr):.0%}" if tr else "—"
        for fam in FAMILIES:
            cells[f"{fam}"] = sum(r[f"viol_{fam}_{gold}"] for r in feas)
        f1 = [r.get(f"rule_f1_{gold}") for r in rs if r.get(f"rule_f1_{gold}") is not None]
        cells["Rule F1"] = f"{sum(f1) / len(f1):.3f}" if f1 else "—"
        if s != reference:
            pairs = [r for r in feas if _key(r) in ref and ref[_key(r)]["planned"]]
            b = sum(1 for r in pairs if r[svr] and not ref[_key(r)][svr])
            c = sum(1 for r in pairs if not r[svr] and ref[_key(r)][svr])
            pvals[s] = mcnemar_exact(b, c)
            cells["b/c"] = f"{b}/{c}"
        planned = [r for r in rs if r["planned"] and not r["expect_infeasible"]]
        cells["DRI shortfall %"] = f"{100 * sum(r['shortfall'] for r in planned) / len(planned):.1f}" if planned else "—"
        cells["Foods"] = f"{sum(r['n_foods'] for r in planned) / len(planned):.1f}" if planned else "—"
        cells["Cost"] = f"{sum(r['cost'] for r in planned) / len(planned):.2f}" if planned else "—"
        cells["Median ms"] = f"{sorted(r['solve_ms'] for r in rs)[len(rs) // 2]:.0f}"
        cells["No plan"] = len(np_)
        table.append(cells)
    adj = holm(pvals)
    for cells in table:
        s = cells["System"]
        cells["p (Holm)"] = fmt_p(adj[s]) if s in adj else "—"
    head = list(dict.fromkeys(k for c in table for k in c))
    lines = ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)]
    for c in table:
        lines.append("| " + " | ".join(str(c.get(h, "—")) for h in head) + " |")
    interim = sum(1 for r in rows if r["system"] == reference and r.get("interim"))
    total = sum(1 for r in rows if r["system"] == reference)
    note = (f"\nGold = {gold}. SVR = share of rule-feasible profiles whose plan breaks at least one gold semantic "
            f"rule (bootstrap 95% CI, {n_boot} resamples over profiles). b/c = discordant pairs vs {reference} "
            "(system worse / system better); p = exact McNemar, Holm-adjusted over the systems shown. "
            "Family columns = number of violations by rule family. No plan = rule-feasible profiles without a plan.")
    if gold == "ext":
        note += (f" {interim}/{total} profiles were scored with at least one gold row whose source text is not yet "
                 "fully verified (see unverified_gold_rows; data/gold/gold_reference.csv, column verified).")
    return "\n".join(lines) + "\n" + note + "\n"


def summarize_conflicts(rows: list[dict]) -> str:
    out = ["| System | Tier | n | Flagged | Planned (relaxed) | Q* minimum | Q* exact | Q* preferred | Injected recall | mean |Q*| |",
           "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    for s in [x for x in LADDER if any(r["system"] == x for r in rows)]:
        for t in ("T4", "T4-G", "T4-S"):
            rs = [r for r in rows if r["system"] == s and r["tier"] == t]
            if not rs:
                continue
            def rate(k):
                v = [r[k] for r in rs if r.get(k) is not None]
                return f"{sum(map(bool, v)) / len(v):.0%} ({sum(map(bool, v))}/{len(v)})" if v else "—"
            fl = [r for r in rs if r["flagged_infeasible"]]
            sizes = [r["mcs_size"] for r in fl if r["status"] == "infeasible_relaxed"]
            out.append(f"| {s} | {t} | {len(rs)} | {len(fl)}/{len(rs)} | "
                       f"{sum(r['status'] == 'infeasible_relaxed' for r in rs)} | {rate('mcs_minimum')} | "
                       f"{rate('mcs_exact')} | {rate('mcs_preferred')} | {rate('injected_recall')} | "
                       f"{(sum(sizes) / len(sizes)) if sizes else float('nan'):.2f} |")
    fa = [r for r in rows if r["system"] == "kg_full" and not r["expect_infeasible"]]
    out.append("")
    out.append(f"False alarms (kg_full flags a rule-feasible profile as infeasible): "
               f"{sum(r['flagged_infeasible'] for r in fa)}/{len(fa)}.")
    out.append("Q* exact = correction set equals one of the brute-force minimum sets; preferred = one that keeps "
               "the most guideline rules (patient targets relaxed first). Injected recall = the injected patient "
               "target is in Q*.")
    return "\n".join(out) + "\n"


def paired_continuous(rows: list[dict], metric: str, a: str, b: str, feasible_only: bool = True) -> dict:
    ra = {_key(r): r for r in rows if r["system"] == a and r["planned"] and (not feasible_only or not r["expect_infeasible"])}
    rb = {_key(r): r for r in rows if r["system"] == b and r["planned"] and (not feasible_only or not r["expect_infeasible"])}
    keys = sorted(set(ra) & set(rb))
    x, y = [float(ra[k][metric]) for k in keys], [float(rb[k][metric]) for k in keys]
    p, n = wilcoxon(x, y)
    return {"metric": metric, "a": a, "b": b, "n": len(keys), "mean_a": sum(x) / len(x) if x else float("nan"),
            "mean_b": sum(y) / len(y) if y else float("nan"), "p": p, "n_nonzero": n}
