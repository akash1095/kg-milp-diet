"""Run every experiment reported in the paper and write results/<part>/.

  ladder       knowledge ladder over all seeds (main table, conflicts table)
  sensitivity  objective settings: weighted w in {0, .1, .25, .5, 1, 2}; lexicographic delta in {.05, .25}
  solvers      the same compiled model on HiGHS, CBC, CP-SAT (exact) and Jaya (heuristic), seed 1
  scale        compile and solve time on SR Legacy pools of 50, 500, 2000 and all foods
  pareto       epsilon-constraint cost-adequacy frontier for three profiles

Usage: PYTHONPATH=src KGDIET_BACKEND=memory python scripts/run_all.py ladder sensitivity solvers scale pareto
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kgdiet.compiler import compile_spec  # noqa: E402
from kgdiet.experiment import (
    LADDER,
    SYSTEMS,
    load_profiles,
    mcs_metrics,
    paired_continuous,
    read_csv,
    run,  # noqa: E402
    summarize,
    summarize_conflicts,
    write_csv,
)
from kgdiet.kg import KG  # noqa: E402
from kgdiet.model import (
    SolveOptions,
    pareto_cost_adequacy,
    plan,
    relaxed_groups,
)  # noqa: E402
from kgdiet.progress import progress  # noqa: E402
from kgdiet.spec import UserSpec  # noqa: E402

PROFILES = (
    ROOT / "profiles" / "v5"
)  # --profiles overrides (v6: profiles/v6, a flat folder)
SOLVERS = ("highs", "cbc", "cpsat", "jaya")
RESULTS = (
    ROOT / "results"
)  # --results overrides, so a new benchmark never overwrites the old results
# Per-stage limits, raised from 10 s / 3 s after a stage-level probe (HiGHS, 14 unproven kg_full profiles, 12 of
# which reached a proven gap): the cost stage needed 7-64 s on T3/T4 profiles and 3 s left 30 % of kg_full runs
# unproven; stages 1-2 are mostly under 10 s but one needed 76 s. A run stops as soon as its gap is proven, so the
# limit only costs time where needed. Two profiles stayed unproven at 100 s and remain reported as such.
BASE = SolveOptions(time_limit=90, stage3_time_limit=120, threads=1)


def one_seed() -> Path:
    """Resolve the seed-1 profile folder used by single-seed experiments.

    Returns:
        Path: ``PROFILES / "seed1"`` for a v5-style benchmark with per-seed
        subfolders, or ``PROFILES`` itself when it is a flat v6-style folder.
    """
    return PROFILES / "seed1" if (PROFILES / "seed1").is_dir() else PROFILES


def log(msg: str) -> None:
    """Print a timestamped, immediately-flushed progress line.

    Args:
        msg: Message to print, prefixed with an ``HH:MM:SS`` timestamp.
    """
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def ladder(jobs: int) -> None:
    """Run the knowledge-ladder experiment over every profile and write the main results.

    Runs all profiles against every system in ``SYSTEMS``, then re-runs
    ``strict_milp`` (repair disabled) on the profiles where ``kg_full`` did
    not reach an optimal status, copying the row over where ``kg_full``
    already solved the strict model. Writes ``results/ladder/runs.csv`` and
    ``results/ladder/summary.md``.

    Args:
        jobs: Number of worker processes to use for parallel runs.
    """
    out = RESULTS / "ladder"
    profs = load_profiles(PROFILES)
    log(f"ladder: {len(profs)} profiles x {len(SYSTEMS)} systems")
    rows = run(
        None,
        out,
        systems=list(SYSTEMS),
        opts=BASE,
        jobs=jobs,
        profiles=profs,
        tag="runs_systems",
    )
    # strict_milp is kg_full with repair off. Where kg_full solved the strict model (status optimal, no
    # conflict) both run the identical model, so the row is copied; elsewhere strict_milp is run.
    full = {(r["seed"], r["profile"]): r for r in rows if r["system"] == "kg_full"}
    need = [
        p
        for p in profs
        if full[(p["meta"].get("seed", ""), p["id"])]["status"] != "optimal"
    ]
    strict = run(
        None,
        out,
        systems=["strict_milp"],
        opts=BASE,
        jobs=jobs,
        profiles=need,
        tag="runs_strict_run",
    )
    for k, r in full.items():
        if r["status"] == "optimal":
            strict.append(
                {**r, "system": "strict_milp", "strict_copied_from_kg_full": True}
            )
    rows += strict
    write_ladder(rows, out)
    log(f"ladder done: {len(rows)} rows")


def write_ladder(rows: list[dict], out: Path) -> None:
    """Write the ladder's raw results and summary report.

    Writes ``out/runs.csv`` and builds ``out/summary.md`` with: SVR against
    legacy and external gold, the conflict-profiles table, paired
    continuous-outcome comparisons against ``kg_full`` (Wilcoxon signed-rank),
    and a per-seed breakdown of ``kg_full`` against external gold.

    Args:
        rows: Run records, one per (profile, system) task.
        out: Output directory to write ``runs.csv`` and ``summary.md`` into.
    """
    write_csv(rows, out / "runs.csv")
    text = (
        "# Knowledge ladder\n\n## Legacy gold (consistency check: same sources as the KG)\n\n"
        + summarize(rows, gold="leg")
        + "\n## External gold\n\n"
        + summarize(rows, gold="ext")
        + "\n## Conflict profiles\n\n"
        + summarize_conflicts(rows)
    )
    cont = []
    for s in ("nutrient_table", "flat_table", "kg_no_hierarchy", "kg_no_context"):
        for m in ("shortfall", "cost", "n_foods"):
            cont.append(paired_continuous(rows, m, s, "kg_full"))
    text += "\n## Paired continuous outcomes vs kg_full (Wilcoxon signed-rank, planned rule-feasible profiles)\n\n"
    text += "| System | Metric | n | mean (system) | mean (kg_full) | p | non-zero pairs |\n| --- | --- | --- | --- | --- | --- | --- |\n"
    for c in cont:
        text += f"| {c['a']} | {c['metric']} | {c['n']} | {c['mean_a']:.3f} | {c['mean_b']:.3f} | {c['p']:.3g} | {c['n_nonzero']} |\n"
    by_seed = "\n## kg_full by seed (external gold)\n\n| Seed | SVR | No plan | Detection |\n| --- | --- | --- | --- |\n"
    for seed in sorted({r["seed"] for r in rows}):
        rs = [r for r in rows if r["system"] == "kg_full" and r["seed"] == seed]
        fe = [r for r in rs if not r["expect_infeasible"] and r["planned"]]
        by_seed += (
            f"| {seed} | {sum(r['svr_ext'] for r in fe)}/{len(fe)} | "
            f"{sum(1 for r in rs if not r['expect_infeasible'] and not r['planned'])} | "
            f"{sum(r['detection_correct'] for r in rs)}/{len(rs)} |\n"
        )
    text += by_seed
    (out / "summary.md").write_text(text, encoding="utf-8")


def patch(jobs: int) -> None:
    """Rerun conflict rows and rescore the rest after the rounding / repair-gap fix (see CHANGES in summary).

    Args:
        jobs: Number of worker processes to use for the reruns.
    """
    from kgdiet.compiler import semantic_rule_set
    from kgdiet.experiment import _gold, score
    from kgdiet.model import compute_intake

    out = RESULTS / "ladder"
    rows = read_csv(out / "runs.csv")
    profs = {(p["meta"].get("seed", ""), p["id"]): p for p in load_profiles(PROFILES)}
    rerun_keys = sorted(
        {
            (r["seed"], r["profile"])
            for r in rows
            if r["tier"] in ("T4", "T4-G", "T4-S")
            or r["status"] in ("infeasible_relaxed", "infeasible")
        }
    )
    log(f"patch: rerunning {len(rerun_keys)} profiles, rescoring the rest")
    new = run(
        None,
        out,
        systems=list(SYSTEMS),
        opts=BASE,
        jobs=jobs,
        profiles=[profs[k] for k in rerun_keys],
        tag="runs_patch",
    )
    new += run(
        None,
        out,
        systems=["strict_milp"],
        opts=BASE,
        jobs=jobs,
        profiles=[profs[k] for k in rerun_keys],
        tag="runs_patch_strict",
    )
    kg = KG.load()
    gl, ge = _gold(None)
    kept = []
    for r in rows:
        if (r["seed"], r["profile"]) in rerun_keys:
            continue
        spec = UserSpec.from_dict(profs[(r["seed"], r["profile"])]).resolve(kg)
        serv = {f"Food:{k}": v for k, v in json.loads(r["servings"]).items()}
        system = "kg_full" if r["system"] == "strict_milp" else r["system"]
        cm = compile_spec(kg, spec, SYSTEMS[system])
        r.update(
            score(spec, serv, compute_intake(kg, serv), gl, ge, semantic_rule_set(cm))
        )
        r["rescored"] = True
        kept.append(r)
    write_ladder(kept + new, out)
    log(f"patch done: {len(kept)} rescored, {len(new)} rerun")


def write_sensitivity(rows: list[dict], out: Path, profs: list[dict]) -> None:
    """Write the objective-sensitivity raw results and summary table.

    Writes ``out/runs.csv`` and a markdown table in ``out/summary.md`` with
    one row per objective setting, reporting SVR (external gold), mean DRI
    shortfall, mean preferred foods used, mean cost, and mean food count.

    Args:
        rows: Run records, one per (profile, objective setting) task.
        out: Output directory to write ``runs.csv`` and ``summary.md`` into.
        profs: Profiles used in the sweep, for resolving each profile's
            preferred-food set.
    """
    write_csv(rows, out / "runs.csv")
    kg = KG.load()
    lines = [
        "| Setting | n | SVR (ext) | DRI shortfall % | preferred foods used (mean) | cost | foods |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ]
    spec_pref = {}
    for p in profs:
        s = UserSpec.from_dict(p).resolve(kg)
        spec_pref[p["id"]] = {f.split(":", 1)[1] for f in s.preferred_ids}
    for st in dict.fromkeys(r["setting"] for r in rows):
        rs = [r for r in rows if r["setting"] == st and r["planned"]]
        used = [
            len(spec_pref[r["profile"]] & set(json.loads(r["servings"]))) for r in rs
        ]
        lines.append(
            f"| {st} | {len(rs)} | {sum(r['svr_ext'] for r in rs)} | "
            f"{100 * sum(r['shortfall'] for r in rs) / len(rs):.2f} | {sum(used) / len(used):.2f} | "
            f"{sum(r['cost'] for r in rs) / len(rs):.2f} | {sum(r['n_foods'] for r in rs) / len(rs):.1f} |"
        )
    (out / "summary.md").write_text(
        "# Objective sensitivity (seed 1, rule-feasible profiles with preferences)\n\n"
        + "\n".join(lines)
        + "\n",
        encoding="utf-8",
    )


def write_solvers(rows: list[dict], out: Path) -> None:
    """Write the solver-comparison raw results and summary table.

    Writes ``out/runs.csv`` and a markdown table in ``out/summary.md``
    comparing every back end in ``SOLVERS`` against HiGHS as the reference:
    planned/infeasible-detection agreement, correction-set and Phi1
    agreement, solve-time percentiles, and mean cost.

    Args:
        rows: Run records, one per (profile, solver) task.
        out: Output directory to write ``runs.csv`` and ``summary.md`` into.
    """
    write_csv(rows, out / "runs.csv")
    by = {sv: {r["profile"]: r for r in rows if r["solver"] == sv} for sv in SOLVERS}
    ref = by["highs"]
    keys = sorted(ref)

    def med(v):
        v = sorted(v)
        return v[len(v) // 2] if v else float("nan")

    head = (
        "| Measure | "
        + " | ".join(SOLVERS)
        + " |\n|"
        + " --- |" * (len(SOLVERS) + 1)
        + "\n"
    )
    lines = []

    def line(name, f):
        lines.append(
            f"| {name} | " + " | ".join(str(f(sv, by[sv])) for sv in SOLVERS) + " |"
        )

    feas = [k for k in keys if not ref[k]["expect_infeasible"]]
    line("profiles", lambda sv, d: len([k for k in keys if k in d]))
    line(
        "planned, rule-feasible",
        lambda sv, d: sum(bool(d[k]["planned"]) for k in feas if k in d),
    )
    line(
        "no plan, rule-feasible",
        lambda sv, d: sum(not d[k]["planned"] for k in feas if k in d),
    )
    line(
        "plans breaking a gold rule (ext)",
        lambda sv, d: sum(d[k]["svr_ext"] for k in feas if k in d and d[k]["planned"]),
    )
    line(
        "energy band missed",
        lambda sv, d: sum(
            not d[k]["energy_ok"] for k in feas if k in d and d[k]["planned"]
        ),
    )
    line(
        "flagged infeasible / expected",
        lambda sv, d: f"{sum(d[k]['flagged_infeasible'] for k in keys if k in d and d[k]['expect_infeasible'])}"
        f"/{sum(1 for k in keys if ref[k]['expect_infeasible'])}",
    )
    line(
        "same status as HiGHS",
        lambda sv, d: sum(d[k]["status"] == ref[k]["status"] for k in keys if k in d),
    )
    rel = [k for k in keys if ref[k]["status"] == "infeasible_relaxed"]
    line(
        "same correction set as HiGHS",
        lambda sv, d: f"{sum(d[k]['correction_set'] == ref[k]['correction_set'] for k in rel if k in d)}/{len(rel)}",
    )
    line(
        "correction set = brute-force minimum",
        lambda sv, d: f"{sum(bool(d[k]['mcs_exact']) for k in rel if k in d)}/{len(rel)}",
    )

    def phi_eq(sv, d):
        both = [
            k
            for k in keys
            if k in d
            and d[k]["status"] == ref[k]["status"] == "optimal"
            and d[k]["phi1"] is not None
            and ref[k]["phi1"] is not None
        ]
        return f"{sum(abs(d[k]['phi1'] - ref[k]['phi1']) <= 1e-3 + 0.01 * abs(ref[k]['phi1']) for k in both)}/{len(both)}"

    line("same adequacy Phi1 as HiGHS (1 %)", phi_eq)

    def phi_gap(sv, d):
        both = [
            k
            for k in keys
            if k in d
            and d[k]["status"] == ref[k]["status"] == "optimal"
            and d[k]["phi1"] is not None
            and ref[k]["phi1"] is not None
        ]
        v = [d[k]["phi1"] - ref[k]["phi1"] for k in both]
        return f"{sum(v) / len(v):.3f}" if v else "—"

    line("mean Phi1 minus HiGHS", phi_gap)

    # line("all stages proven optimal", lambda sv, d: sum(bool(d[k]["proven_optimal"]) for k in keys if k in d))
    def all_proven(sv, d):
        runs = [d[k] for k in keys if k in d and d[k]["planned"]]
        return f"{sum(all(bool(r[f'proven{i}']) for i in (1, 2, 3)) for r in runs)}/{len(runs)}"

    line("all stages proven, runs with a plan", all_proven)
    line(
        "median solve s",
        lambda sv, d: f"{med([d[k]['solve_ms'] for k in keys if k in d]) / 1000:.1f}",
    )
    line(
        "90th pct solve s",
        lambda sv, d: (
            f"{sorted(d[k]['solve_ms'] for k in keys if k in d)[int(0.9 * len(d))] / 1000:.1f}"
            if d
            else "—"
        ),
    )
    line(
        "mean cost (planned, rule-feasible)",
        lambda sv, d: f"{sum(d[k]['cost'] for k in feas if k in d and d[k]['planned']) / max(1, sum(1 for k in feas if k in d and d[k]['planned'])):.2f}",
    )
    text = (
        f"# Back ends on one compiled model (kg_full, seed 1, {len(keys)} profiles)\n\n"
        + head
        + "\n".join(lines)
        + "\n\nJaya runs one weighted objective for the whole time limit and cannot repair (no minimality "
        "certificate); its plans are scored only by the independent checker.\n"
    )
    (out / "summary.md").write_text(text, encoding="utf-8")


def rescore(_jobs: int) -> None:
    """Recompute every score from the saved servings (plans unchanged), then rebuild the summaries.

    Args:
        _jobs: Unused; kept for a uniform per-part call signature in ``main``.
    """
    from kgdiet.compiler import semantic_rule_set
    from kgdiet.experiment import _gold, score
    from kgdiet.model import compute_intake

    kg = KG.load()
    gl, ge = _gold(None)
    profs = {
        (str(p["meta"].get("seed", "") or ""), p["id"]): p
        for p in load_profiles(PROFILES)
    }
    cache: dict = {}
    for part in ("ladder", "sensitivity", "solvers"):
        path = RESULTS / part / "runs.csv"
        if not path.exists():
            continue
        rows = read_csv(path)
        # changed = 0
        changed = sets = 0
        for r in rows:
            key = (
                str(r["seed"] or ""),
                r["profile"],
            )  # v6 has no seed: read_csv gives None, profiles give ""
            spec = UserSpec.from_dict(profs[key]).resolve(kg)
            system = "kg_full" if r["system"] == "strict_milp" else r["system"]
            if (key, system) not in cache:
                cache[(key, system)] = semantic_rule_set(
                    compile_spec(kg, spec, SYSTEMS[system])
                )
            serv = {f"Food:{k}": v for k, v in json.loads(r["servings"]).items()}
            before = (r["svr_ext"], r["svr_leg"])
            r.update(
                score(
                    spec, serv, compute_intake(kg, serv), gl, ge, cache[(key, system)]
                )
            )
            changed += before != (r["svr_ext"], r["svr_leg"])
            if (
                r["status"] == "infeasible_relaxed"
            ):  # the set named must be the set the saved plan relaxes
                q = relaxed_groups(kg, compile_spec(kg, spec, SYSTEMS[system]), serv)
                sets += " | ".join(q) != (r["correction_set"] or "")
                r["correction_set"] = " | ".join(q)
                r.update(mcs_metrics(spec.meta, q))
        # log(f"rescore {part}: {len(rows)} rows, {changed} verdicts changed")
        log(
            f"rescore {part}: {len(rows)} rows, {changed} verdicts changed, {sets} correction sets corrected"
        )
        if part == "ladder":
            write_ladder(rows, RESULTS / part)
        elif part == "sensitivity":
            write_sensitivity(
                rows,
                RESULTS / part,
                [
                    profs[k]
                    for k in sorted(
                        {(str(r["seed"] or ""), r["profile"]) for r in rows}
                    )
                ],
            )
        else:
            write_solvers(rows, RESULTS / part)


def sensitivity(jobs: int) -> None:
    """Run the objective-sensitivity sweep and write its results.

    Runs ``kg_full`` on seed-1, rule-feasible profiles that have food
    preferences, once per weighted ``pref_weight`` setting and once per
    lexicographic ``delta`` setting, to measure how the cost / adequacy /
    preference trade-off moves as the objective changes.

    Args:
        jobs: Number of worker processes to use for parallel runs.
    """
    out = RESULTS / "sensitivity"
    profs = [
        p
        for p in load_profiles(one_seed())
        if p.get("preferred_foods") and not p["expect_infeasible"]
    ]
    settings = [("weighted", 0.0, w) for w in (0.0, 0.1, 0.25, 0.5, 1.0, 2.0)] + [
        ("lex", d, 0.5) for d in (0.0, 0.05, 0.25)
    ]
    rows = []
    for obj, delta, w in settings:
        log(f"sensitivity {obj} delta={delta} w={w}: {len(profs)} profiles")
        rows += run(
            None,
            out,
            systems=["kg_full"],
            opts=replace(BASE, objective=obj, delta=delta, pref_weight=w),
            jobs=jobs,
            profiles=profs,
            tag=f"runs_{obj}_{delta}_{w}",
        )
    for r in rows:
        r["setting"] = f"{r['objective']} d={r['delta']} w={r['pref_weight']}"
    write_sensitivity(rows, out, profs)
    log("sensitivity done")


def solvers(jobs: int) -> None:
    """Run the solver-comparison experiment and write its results.

    Solves the same compiled ``kg_full`` model with every back end in
    ``SOLVERS`` (HiGHS, CBC, CP-SAT, Jaya) over the seed-1 profile set, to
    check that solution quality is solver-independent and compare solve
    times.

    Args:
        jobs: Number of worker processes to use for parallel runs.
    """
    out = RESULTS / "solvers"
    profs = load_profiles(one_seed())
    rows = []
    for solver in SOLVERS:
        log(f"solvers: {solver}")
        o = replace(
            BASE, solver=solver
        )  # same budget for every back end, Jaya included
        if solver == "jaya":
            o = replace(o, seed=1)
        rows += run(
            None,
            out,
            systems=["kg_full"],
            opts=o,
            jobs=jobs,
            profiles=profs,
            tag=f"runs_{solver}",
        )
    write_solvers(rows, out)
    log("solvers done")


def scale(_jobs: int) -> None:
    """Run the scalability experiment and write its results.

    Compiles and solves 8 representative, feasible T2/T3 seed-1 profiles
    (preferences stripped) against SR Legacy food pools of increasing size
    (50, 500, 2000, all) on HiGHS and CP-SAT, recording load/compile/solve
    time and model size at each pool size.

    Args:
        _jobs: Unused; kept for a uniform per-part call signature in ``main``.
    """
    out = RESULTS / "scale"
    out.mkdir(parents=True, exist_ok=True)
    base = [
        p
        for p in load_profiles(one_seed())
        if p["tier"] in ("T2", "T3") and not p["expect_infeasible"]
    ]
    pick = base[:: max(1, len(base) // 8)][:8]
    rows = []
    bar = progress(8 * len(pick), "scale runs", every=8)
    for pool, solver in [
        (p_, s_) for p_ in ("n50", "n500", "n2000", "all") for s_ in ("highs", "cpsat")
    ]:
        t0 = time.perf_counter()
        kg = KG.load(ROOT / "data_scale" / pool)
        load_ms = (time.perf_counter() - t0) * 1000
        for raw in pick:
            raw = {k: v for k, v in raw.items() if k != "preferred_foods"}
            s = UserSpec.from_dict(raw).resolve(kg)
            t0 = time.perf_counter()
            cm = compile_spec(kg, s)
            comp_ms = (time.perf_counter() - t0) * 1000
            p = plan(
                kg,
                cm,
                opts=replace(BASE, time_limit=60, stage3_time_limit=20, solver=solver),
            )
            rows.append(
                {
                    "pool": pool,
                    "solver": solver,
                    "n_foods_pool": len(kg.ids("Food")),
                    "profile": s.id,
                    "load_ms": round(load_ms),
                    "n_model_vars": p.model_stats.get("vars"),
                    "compile_ms": round(comp_ms, 1),
                    "n_exclusions": len(cm.exclusions),
                    "n_vars": 2 * len(cm.allowed_foods) * (1 + len(cm.meals or {})),
                    "status": p.status,
                    "proven_optimal": p.proven_optimal,
                    "proven1": p.stage_proven.get("s1"),
                    "proven2": p.stage_proven.get("s2"),
                    "proven3": p.stage_proven.get("s3"),
                    "gap3": p.stage_values.get("gap3"),
                    "phi1": p.stage_values.get("phi1"),
                    "solve_ms": p.solve_ms,
                }
            )
            log(f"scale {pool} {solver} {s.id}: {p.status} {p.solve_ms:.0f} ms")
            write_csv(rows, out / "runs.csv")
            bar.update(1)
    bar.close()
    write_scale(rows, out)
    log("scale done")


def write_scale(rows: list[dict], out: Path) -> None:
    """Write the scalability summary table.

    Writes a markdown table in ``out/summary.md``, grouped by pool size and
    solver, reporting median compile time, median exclusion/variable counts,
    median and max solve time, and proven/planned counts.

    Args:
        rows: Run records, one per (pool, solver, profile) task.
        out: Output directory to write ``summary.md`` into.
    """
    lines = [
        "| Pool | Solver | Foods | Compile ms (median) | Exclusions (median) | Variables (median) | Solve s (median) | Solve s (max) | proven | planned |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for pool, solver in dict.fromkeys(
        (r["pool"], r.get("solver", "highs")) for r in rows
    ):
        rs = [
            r for r in rows if r["pool"] == pool and r.get("solver", "highs") == solver
        ]
        srt = lambda k: sorted(r[k] for r in rs)  # noqa: E731
        lines.append(
            f"| {pool} | {solver} | {rs[0]['n_foods_pool']} | {srt('compile_ms')[len(rs) // 2]:.1f} | "
            f"{srt('n_exclusions')[len(rs) // 2]} | {srt('n_model_vars')[len(rs) // 2]} | {srt('solve_ms')[len(rs) // 2] / 1000:.1f} | "
            f"{max(r['solve_ms'] for r in rs) / 1000:.1f} | {sum(bool(r['proven_optimal']) for r in rs)}/{len(rs)} | "
            f"{sum(r['status'] in ('optimal', 'infeasible_relaxed') for r in rs)}/{len(rs)} |"
        )
    (out / "summary.md").write_text(
        "# Scalability (SR Legacy pools, 8 seed-1 profiles, preferences removed)\n\n"
        + "\n".join(lines)
        + "\n",
        encoding="utf-8",
    )


def pareto(_jobs: int) -> None:
    """Run the cost-adequacy Pareto frontier experiment and write its results.

    For a small set of hand-picked, clinically interesting profiles, sweeps
    an epsilon-constraint on nutrient shortfall to trace the cost-vs-adequacy
    frontier. Writes ``results/pareto/frontier.csv``.

    Args:
        _jobs: Unused; kept for a uniform per-part call signature in ``main``.
    """
    out = RESULTS / "pareto"
    out.mkdir(parents=True, exist_ok=True)
    kg = KG.load()
    rows = []
    ids_file = (
        PROFILES / "frontier_ids.txt"
    )  # v6: four profiles chosen after the review sample is approved
    if ids_file.exists():
        names = [
            x.strip() for x in ids_file.read_text(encoding="utf-8").split() if x.strip()
        ]
        paths = {n: PROFILES / f"{n}.json" for n in names}
    else:  # v5: the three hand-written profiles
        names = ["p04_t2dm", "p08_jain_ckd3", "p10_htn_ckd3_conflict"]
        paths = {n: ROOT / "profiles" / f"{n}.json" for n in names}
    bar = progress(len(names), "frontier profiles", unit="profile", every=1)
    for name in names:
        s = UserSpec.from_file(paths[name]).resolve(kg)
        pts = pareto_cost_adequacy(
            kg,
            compile_spec(kg, s),
            n_points=15 if ids_file.exists() else 10,
            opts=replace(BASE, time_limit=20),
        )
        for pnt in pts:
            rows.append(
                {
                    "profile": name,
                    **{k: v for k, v in pnt.items() if k != "shortfall"},
                    "shortfall_detail": json.dumps(pnt["shortfall"]),
                }
            )
        log(f"pareto {name}: {len(pts)} points")
        bar.update(1)
    bar.close()
    write_csv(rows, out / "frontier.csv")
    log("pareto done")


def main() -> None:
    """Parse CLI arguments and run each requested experiment part in order.

    Supported parts: ``ladder``, ``patch``, ``rescore``, ``sensitivity``,
    ``solvers``, ``scale``, ``pareto``. ``--profiles`` and ``--results``
    override the default ``profiles/v5`` and ``results`` folders.
    """
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "parts",
        nargs="+",
        choices=[
            "ladder",
            "patch",
            "rescore",
            "sensitivity",
            "solvers",
            "scale",
            "pareto",
        ],
    )
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument(
        "--profiles", default=None, help="profile folder (default profiles\v5)"
    )
    ap.add_argument("--results", default=None, help="results folder (default results)")
    args = ap.parse_args()
    global PROFILES, RESULTS
    if args.profiles:
        PROFILES = (ROOT / args.profiles).resolve()
    if args.results:
        RESULTS = (ROOT / args.results).resolve()
    for part in args.parts:
        globals()[part](args.jobs)


if __name__ == "__main__":
    main()
