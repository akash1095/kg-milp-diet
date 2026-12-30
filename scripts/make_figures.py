"""Paper figures from results/ (PDF + PNG in results/figures/).

Colours: categorical slots 1-4 of the validated reference palette (adjacent CVD dE >= 11.8);
every figure has a matching table in results/*/summary.md (contrast relief).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from kgdiet.experiment import LADDER, read_csv  # noqa: E402
from kgdiet.stats import bootstrap_ci  # noqa: E402

S1, S2, S3, S4 = "#257de0", "#f47230", "#00b894", "#f2a600"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
# v6 results (results_v6/) are the current, complete run; results/ is the stale v5 output.
RES = ROOT / "results_v6"
PROFILES = ROOT / "profiles" / "v6"
OUT = RES / "figures"
PAPER_FIG = (
    ROOT / "paper" / "kbs_draft" / "figures"
)  # the paper includes figures from here
LABEL = {
    "nutrient_table": "Nutrient table",
    "flat_table": "Flat rule table",
    "kg_no_hierarchy": "KG, no closure",
    "kg_no_context": "KG, no conditions",
    "kg_full": "KG (full)",
    "strict_milp": "KG, strict (no repair)",
    "name_filter": "Name filter",
}

plt.rcParams.update(
    {
        "font.family": "DejaVu Sans",
        "font.size": 9,
        "axes.edgecolor": INK2,
        "axes.labelcolor": INK,
        "xtick.color": INK2,
        "ytick.color": INK2,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.grid": True,
        "grid.color": GRID,
        "grid.linewidth": 0.6,
        "axes.axisbelow": True,
        "legend.frameon": False,
        "figure.dpi": 150,
    }
)


def save(fig, name: str, tight: bool = True) -> None:
    """Write PDF and PNG; tight=False keeps the exact figure size, so a paper figure prints at full scale."""
    box = {"bbox_inches": "tight"} if tight else {}
    OUT.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT / f"{name}.pdf", **box)
    fig.savefig(OUT / f"{name}.png", dpi=200, **box)
    if PAPER_FIG.exists():
        fig.savefig(PAPER_FIG / f"{name}.pdf", **box)
    plt.close(fig)


def fig_svr(rows: list[dict]) -> None:
    """External gold only: on this pool the legacy gold gives identical values (see summary.md)."""
    systems = [
        s for s in LADDER if s != "strict_milp" and any(r["system"] == s for r in rows)
    ]
    fig, ax = plt.subplots(figsize=(5.6, 2.3))
    for i, s in enumerate(systems):
        v = [
            r["svr_ext"]
            for r in rows
            if r["system"] == s and not r["expect_infeasible"] and r["planned"]
        ]
        m, lo, hi = bootstrap_ci(v, n_boot=10_000)
        ax.plot([lo * 100, hi * 100], [i, i], color=S1, lw=2.5, solid_capstyle="round")
        ax.plot(m * 100, i, "o", ms=7, color=S1, mec="white", mew=1.2)
        ax.text(
            hi * 100 + 1.5,
            i,
            f"{m * 100:.1f}% (n={len(v)})",
            va="center",
            fontsize=7.5,
            color=INK2,
        )
    ax.set_yticks(range(len(systems)), [LABEL[s] for s in systems])
    ax.invert_yaxis()
    ax.set_xlabel("Plans breaking at least one gold rule (%), 95% bootstrap CI")
    ax.set_xlim(0, 100)
    ax.grid(axis="y", visible=False)
    save(fig, "fig_svr_ladder")


def fig_families(rows: list[dict]) -> None:
    """Violations by rule family, in two sizes: one journal column and full text width."""
    _families(
        rows,
        "fig_violation_families",
        (3.3, 2.35),
        small=7,
        large=8,
        pad=2,
        x_max=160,
        min_label=9,
        gap=0.8,
    )
    _families(
        rows,
        "fig_violation_families_wide",
        (6.85, 2.3),
        small=8.5,
        large=9.5,
        pad=1,
        x_max=150,
        min_label=5,
        gap=1.6,
    )


def _families(
    rows: list[dict],
    name: str,
    size: tuple[float, float],
    small: float,
    large: float,
    pad: float,
    x_max: float,
    min_label: int,
    gap: float,
) -> None:
    """Stacked bars; row names as in the ladder table, segments of at least min_label violations labelled."""
    paper_name = {
        "kg_no_hierarchy": "kg_no_closure",
        "kg_no_context": "kg_no_conditions",
    }
    systems = [
        s for s in LADDER if s != "strict_milp" and any(r["system"] == s for r in rows)
    ]
    fams = [("allergy", S1), ("diet", S2), ("drug", S3), ("condition", S4)]
    fig, ax = plt.subplots(figsize=size, layout="constrained")
    for i, s in enumerate(systems):
        rs = [
            r
            for r in rows
            if r["system"] == s and not r["expect_infeasible"] and r["planned"]
        ]
        left = 0
        for fam, color in fams:
            v = sum(r[f"viol_{fam}_ext"] for r in rs)
            if v:
                ax.barh(
                    i,
                    v,
                    left=left,
                    height=0.64,
                    color=color,
                    edgecolor="white",
                    linewidth=1.2,
                )
                if v >= min_label:
                    ax.text(
                        left + v / 2,
                        i,
                        str(v),
                        ha="center",
                        va="center",
                        fontsize=small,
                        color="white" if color == S1 else INK,
                    )
            left += v
        ax.text(
            left + pad,
            i,
            str(left),
            va="center",
            fontsize=large,
            color=INK,
            fontweight="bold",
        )
    ax.legend(
        [plt.Rectangle((0, 0), 1, 1, color=c) for _, c in fams],
        [f.capitalize() for f, _ in fams],
        ncol=4,
        loc="lower right",
        bbox_to_anchor=(1.0, 1.0),
        borderaxespad=0.3,
        fontsize=small + 0.5,
        handlelength=1,
        handleheight=1,
        handletextpad=0.4,
        columnspacing=gap,
    )
    ax.set_yticks(
        range(len(systems)),
        [paper_name.get(s, s) for s in systems],
        family="DejaVu Sans Mono",
        fontsize=small,
        color=INK,
    )
    ax.set_ylim(len(systems) - 0.45, -0.55)
    ax.set_xlim(0, x_max)
    ax.tick_params(axis="y", length=0)
    ax.tick_params(axis="x", labelsize=small)
    ax.set_xlabel("Gold-rule violations", fontsize=large)
    ax.grid(axis="y", visible=False)
    save(fig, name, tight=False)


def pref_used(rows: list[dict]) -> dict[str, float]:
    """Mean number of the profile's preferred foods that appear in the plan, per setting."""
    from kgdiet.experiment import load_profiles
    from kgdiet.kg import KG
    from kgdiet.spec import UserSpec

    kg = KG.load()
    pref = {
        p["id"]: {
            f.split(":", 1)[1] for f in UserSpec.from_dict(p).resolve(kg).preferred_ids
        }
        for p in load_profiles(PROFILES)
        if p.get("preferred_foods")
    }
    out: dict[str, list[int]] = {}
    for r in rows:
        if r["planned"]:
            key = f"{r['objective']} d={float(r['delta'])} w={float(r['pref_weight'])}"
            out.setdefault(key, []).append(
                len(pref.get(r["profile"], set()) & set(json.loads(r["servings"])))
            )
    return {k: sum(v) / len(v) for k, v in out.items()}


def fig_sensitivity(rows: list[dict]) -> None:
    w_rows = [r for r in rows if r["objective"] == "weighted" and r["planned"]]
    ws = sorted({r["pref_weight"] for r in w_rows})
    prefs = pref_used(rows)
    short = [
        100
        * sum(r["shortfall"] for r in w_rows if r["pref_weight"] == w)
        / max(1, sum(r["pref_weight"] == w for r in w_rows))
        for w in ws
    ]
    used = [prefs.get(f"weighted d=0.0 w={float(w)}", float("nan")) for w in ws]
    fig, axes = plt.subplots(1, 2, figsize=(5.6, 2.2), sharex=True)
    for ax, y, lab in (
        (axes[0], short, "Mean DRI shortfall (%)"),
        (axes[1], used, "Preferred foods used (mean)"),
    ):
        ax.plot(ws, y, "-o", color=S1, lw=2, ms=5, mec="white", mew=1)
        ax.set_title(lab, fontsize=8.5, color=INK, loc="left")
        ax.set_xscale("symlog", linthresh=0.1)
        ax.set_xticks(ws, [f"{w:g}" for w in ws])
        ax.set_xlabel("preference weight w")
    axes[0].set_ylim(0, max(short) * 1.25)
    lex = [
        r for r in rows if r["objective"] == "lex" and r["delta"] == 0 and r["planned"]
    ]
    if lex:
        m = 100 * sum(r["shortfall"] for r in lex) / len(lex)
        axes[0].axhline(m, color=S2, lw=1.5, ls="--")
        axes[0].text(ws[0], m, " lexicographic", color=INK2, fontsize=7, va="bottom")
        lu = prefs.get("lex d=0.0 w=0.5")
        if lu is not None:
            axes[1].axhline(lu, color=S2, lw=1.5, ls="--")
            axes[1].text(
                ws[0], lu, " lexicographic", color=INK2, fontsize=7, va="bottom"
            )
    fig.tight_layout()
    save(fig, "fig_sensitivity")


def fig_scale(rows: list[dict]) -> None:
    pools = list(dict.fromkeys(r["pool"] for r in rows))
    fig, ax = plt.subplots(figsize=(3.8, 2.5))
    for solver, color, lab in (("highs", S1, "HiGHS"), ("cpsat", S2, "CP-SAT")):
        rs = [r for r in rows if r.get("solver", "highs") == solver]
        if not rs:
            continue
        ps = [p for p in pools if any(r["pool"] == p for r in rs)]
        n = [next(r["n_foods_pool"] for r in rs if r["pool"] == p) for p in ps]
        med = [
            sorted(r["solve_ms"] / 1000 for r in rs if r["pool"] == p)[
                sum(r["pool"] == p for r in rs) // 2
            ]
            for p in ps
        ]
        lo = [min(r["solve_ms"] / 1000 for r in rs if r["pool"] == p) for p in ps]
        hi = [max(r["solve_ms"] / 1000 for r in rs if r["pool"] == p) for p in ps]
        ax.fill_between(n, lo, hi, color=color, alpha=0.15, lw=0)
        ax.plot(n, med, "-o", color=color, lw=2, ms=5, mec="white", mew=1, label=lab)
        ax.text(n[-1] * 1.1, med[-1], lab, va="center", fontsize=7.5, color=INK2)
    ax.legend(fontsize=7.5, loc="upper left")
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Foods in the pool")
    ax.set_ylabel("Plan time (s), median and range")
    save(fig, "fig_scalability")


def fig_pareto(rows: list[dict]) -> None:
    fig, ax = plt.subplots(figsize=(3.8, 2.6))
    names = {
        "v6_frontier_t2dm_ckd3": "Diabetes + kidney disease",
        "v6_011_T2": "Kidney disease + dialysis",
        "v6_052_T3": "Vegan diet + osteoporosis",
        "v6_005_T1": "Pregnancy (no condition)",
    }
    for (pid, lab), color in zip(names.items(), (S1, S2, S3, S4)):
        allp = sorted(
            (r["cost"], r["phi1"], bool(r["proven"]))
            for r in rows
            if r["profile"] == pid
        )
        pts, best = [], float(
            "inf"
        )  # non-dominated points only (same rule as make_tables.pareto)
        for p in allp:
            if p[1] < best - 1e-6:
                pts.append(p)
                best = p[1]
        if pts:
            ax.plot(
                [p[0] for p in pts],
                [p[1] for p in pts],
                "-",
                color=color,
                lw=2,
                label=lab,
            )
            for (
                x,
                y,
                ok,
            ) in (
                pts
            ):  # filled = proven optimal within the gap; hollow = time limit reached
                ax.plot(
                    x, y, "o", ms=4, color=color if ok else "white", mec=color, mew=1.2
                )
    ax.set_xlabel("Daily cost (USD, PP-NAP 2017/18)")
    ax.set_ylabel("Adequacy loss $\\Phi_1$")
    ax.legend(fontsize=7.5)
    save(fig, "fig_pareto")


def fig_solvers(rows: list[dict]) -> None:
    """Plan time per back end on the same compiled models (seed 1), one dot per profile, median marked."""
    order = [
        ("highs", "HiGHS"),
        ("cbc", "CBC"),
        ("cpsat", "CP-SAT"),
        ("jaya", "Jaya (heuristic)"),
    ]
    fig, ax = plt.subplots(figsize=(5.6, 2.2))
    import random

    rng = random.Random(3)
    for i, (sv, lab) in enumerate(order):
        t = sorted(r["solve_ms"] / 1000 for r in rows if r["solver"] == sv)
        if not t:
            continue
        ax.scatter(
            t,
            [i + rng.uniform(-0.18, 0.18) for _ in t],
            s=9,
            color=S1,
            alpha=0.45,
            lw=0,
        )
        m = t[len(t) // 2]
        ax.plot([m, m], [i - 0.3, i + 0.3], color=INK, lw=2)
        ax.text(
            max(t) * 1.15, i, f"median {m:.1f} s", va="center", fontsize=7.5, color=INK2
        )
    ax.set_yticks(range(len(order)), [lab for _, lab in order])
    ax.invert_yaxis()
    ax.set_xscale("log")
    ax.set_xlabel("Plan time per profile (s, log scale), kg_full, 110 profiles")
    ax.grid(axis="y", visible=False)
    save(fig, "fig_solvers")


def main() -> None:
    res = RES
    if (res / "ladder" / "runs.csv").exists():
        rows = read_csv(res / "ladder" / "runs.csv")
        fig_svr(rows)
        fig_families(rows)
    if (res / "solvers" / "runs.csv").exists():
        fig_solvers(read_csv(res / "solvers" / "runs.csv"))
    if (res / "sensitivity" / "runs.csv").exists():
        fig_sensitivity(read_csv(res / "sensitivity" / "runs.csv"))
    if (res / "scale" / "runs.csv").exists():
        fig_scale(read_csv(res / "scale" / "runs.csv"))
    if (res / "pareto" / "frontier.csv").exists():
        fig_pareto(read_csv(res / "pareto" / "frontier.csv"))
    print(f"figures in {OUT}")


if __name__ == "__main__":
    main()
