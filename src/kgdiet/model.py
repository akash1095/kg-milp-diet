"""Planning and repair models over the solver-neutral ``LinearModel``.

Planning model (paper, Section 3)
  variables  x[f,m] integer servings per meal slot, y[f] binary use indicator, d[g] goal shortfall
  rows       merged hard bounds, energy-relative rows, meal energy shares,
             y_f <= q_f <= U_f * y_f, sum_f y_f <= max_foods, goals I_g + d_g >= target_g
  objective  lexicographic (default):
               1. min Phi1 = sum_g w_g d_g / target_g                        (adequacy)
               2. min Phi2 = lam * sum_{soft-avoid} q_f - sum_{preferred} y_f
                  s.t. Phi1 <= Phi1* + delta                                  (acceptability)
               3. min Phi3 = sum_f price_f q_f + eta * sum_f y_f
                  s.t. Phi1 <= Phi1* + delta, Phi2 <= Phi2*                   (cost)
             or "weighted": one weighted sum, kept for the sensitivity study.

Repair model (paper, Section 3)
  Every bound from every source becomes its own row (not merged), grouped by the source statement
  that produced it (statement id, patient target, DRI upper level). Each relaxable row gets a slack
  e_k <= ebar_k * z_g with one binary z_g per group. Stage 1 minimises sum_g w_g z_g (a
  minimum-cardinality correction set; patient targets weigh slightly less than guideline
  statements, so ties go to the patient); stage 2 fixes that value and minimises the normalised
  slack; stage 3 picks the best plan among the minimal repairs. Exclusions and the energy band are
  never relaxed.

The drivers below only build ``LinearModel`` objects and call ``backends.solve``; no solver
library is imported here, so every exact back end runs the identical model.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from .backends import EXACT, Result, SolverParams, available
from .backends import solve as backend_solve
from .compiler import CompiledModel, Prov
from .kg import BaseKG
from .lp import Expr, LinearModel
from .verify import TOL

PER_MEAL_MAX_SERVINGS = 2
SOFT_AVOID_PENALTY = 0.5  # lambda
PARSIMONY = 0.002  # eta
PREFERENCE_WEIGHT = 0.5  # weighted variant: a preference is worth w missed DRI goals
USER_GROUP_WEIGHT = 1.0
RULE_GROUP_WEIGHT = 1.01


@dataclass
class SolveOptions:
    objective: str = "lex"  # lex | weighted
    delta: float = 0.0  # adequacy tolerance for preferences (lex)
    pref_weight: float = PREFERENCE_WEIGHT  # weighted only
    repair: bool = True  # False = strict model (no repair)
    time_limit: int = 10  # per stage
    stage3_time_limit: int = (
        3  # cost stage (tertiary objective; incumbent kept at the limit)
    )
    solver: str = "auto"  # highs | cbc | cpsat | jaya | auto
    threads: int | None = None
    gap: float = 0.01
    seed: int = 0


@dataclass
class Plan:
    status: str  # optimal | infeasible_relaxed | infeasible | no_plan | error
    servings: dict[str, int] = field(default_factory=dict)
    meal_servings: dict[str, dict[str, int]] = field(default_factory=dict)
    intake: dict[str, float] = field(default_factory=dict)
    cost: float = 0.0
    objective: float | None = None
    stage_values: dict[str, float] = field(default_factory=dict)
    # proof per lexicographic stage (within the gap): s1 adequacy / minimum correction set,
    # s2 preferences / minimum relaxation, s3 parsimony tie-break; a weighted or Jaya run has s1 only
    stage_proven: dict[str, bool] = field(default_factory=dict)
    solve_ms: float = 0.0
    relaxations: list[dict] = field(default_factory=list)  # rows relaxed by the repair
    correction_set: list[str] = field(default_factory=list)  # rule groups relaxed (Q*)
    conflicts: list[dict] = field(
        default_factory=list
    )  # bound conflicts found before solving
    conflict_level: str = ""  # bound | model
    message: str = ""
    proven_optimal: bool = True
    gap: float | None = None
    solver: str = ""
    model_stats: dict = field(default_factory=dict)

    @property
    def feasible(self) -> bool:
        return self.status == "optimal"


def _k(nid: str) -> str:
    return nid.split(":", 1)[1]


def _ms(t0: float) -> float:
    return round((time.perf_counter() - t0) * 1000, 1)


def backend_name(opts: SolveOptions) -> str:
    if opts.solver != "auto":
        return opts.solver
    have = available()
    return "highs" if "highs" in have else ("cbc" if "cbc" in have else "cpsat")


def _params(
    opts: SolveOptions, time_limit: float | None = None, gap: float | None = None
) -> SolverParams:
    return SolverParams(
        backend_name(opts),
        time_limit or opts.time_limit,
        opts.gap if gap is None else gap,
        opts.threads or 1,
        opts.seed,
    )


def group_of(b_rule: str, prov: Prov, nutrient: str, sense: str) -> str:
    """Rule group of a bound: the source statement it came from."""
    if b_rule == "M1":
        return f"user:{nutrient}:{sense}"
    if b_rule == "M10":
        return f"dri_ul:{nutrient}"
    if prov.group:
        return prov.group
    if prov.rule_id:
        return prov.rule_id
    return f"{b_rule}:{nutrient}:{sense}"


# ---------------------------------------------------------------- model builder
class Core:
    """Variables and structural rows shared by the planning and repair models."""

    def __init__(self, kg: BaseKG, cm: CompiledModel, name: str) -> None:
        self.m = LinearModel(name)
        self.cm = cm
        self.foods = cm.allowed_foods
        self.fn = {f: kg.nodes[f] for f in self.foods}
        self.coef = {
            f: {
                n: amt / 100.0 * self.fn[f]["serving_g"]
                for n, amt in kg.food_nutrients(f).items()
            }
            for f in self.foods
        }
        self.x: dict[tuple[str, str], str] = {}
        if cm.meals:
            for mid, info in cm.meals.items():
                for f in self.foods:
                    if f in info["foods"]:
                        ub = min(PER_MEAL_MAX_SERVINGS, self.fn[f]["max_servings"])
                        name = f"x_{_k(f)}_{_k(mid)}"
                        self.m.add_var(name, 0, ub, "I")
                        self.x[f, mid] = name
        else:
            for f in self.foods:
                name = f"x_{_k(f)}"
                self.m.add_var(name, 0, self.fn[f]["max_servings"], "I")
                self.x[f, "day"] = name
        self.q = {f: Expr() for f in self.foods}
        for (f, _), name in self.x.items():
            self.q[f].add(Expr.var(name))
        self.y = {f: self.m.add_var(f"y_{_k(f)}", kind="B") for f in self.foods}
        for f in self.foods:
            u = self.fn[f]["max_servings"]
            # y_f = 1 exactly when food f is served: q_f >= y_f and q_f <= U_f * y_f
            self.m.add_row(
                f"LINK_{_k(f)}", self.q[f] - self.y[f] * u, "<=", 0.0, tag="structural"
            )
            self.m.add_row(
                f"LINKLO_{_k(f)}", self.q[f] - self.y[f], ">=", 0.0, tag="structural"
            )
        self.m.add_row(
            "M1_max_foods",
            Expr.total(self.y.values()),
            "<=",
            cm.max_foods,
            tag="structural",
        )
        self.energy = self.intake("energy_kcal")
        if cm.meals:
            for mid, info in cm.meals.items():
                e_m = Expr.total(
                    Expr.var(v, self.coef[f].get("energy_kcal", 0.0))
                    for (f, mm), v in self.x.items()
                    if mm == mid
                )
                self.m.add_row(
                    f"M11_{_k(mid)}_min",
                    e_m - self.energy * info["share_min"],
                    ">=",
                    0.0,
                    tag="structural",
                )
                self.m.add_row(
                    f"M11_{_k(mid)}_max",
                    e_m - self.energy * info["share_max"],
                    "<=",
                    0.0,
                    tag="structural",
                )
        # goals (soft): I_g + d_g >= target_g
        self.d: dict[int, Expr] = {}
        d_rows = {}
        for i, g in enumerate(cm.goals):
            name = f"d{i}_{g.nutrient}"
            self.d[i] = self.m.add_var(
                name, 0, g.target
            )  # shortfall never exceeds the target
            d_rows[name] = len(self.m.rows)
            self.m.add_row(
                f"G{i}_{g.nutrient}",
                self.intake(g.nutrient) + self.d[i],
                ">=",
                g.target,
                tag="goal",
            )
        self.m.meta = {
            "x": list(self.x.values()),
            "y_of": {
                f"y_{_k(f)}": [v for (ff, _), v in self.x.items() if ff == f]
                for f in self.foods
            },
            "d_rows": d_rows,
        }

    def intake(self, n: str) -> Expr:
        out = Expr()
        for f in self.foods:
            c = self.coef[f].get(n, 0.0)
            if c:
                out.add(self.q[f], c)
        return out

    def max_intake(self, n: str) -> float:
        return sum(
            max(0.0, self.coef[f].get(n, 0.0)) * self.fn[f]["max_servings"]
            for f in self.foods
        )

    def phi1(self) -> Expr:
        return Expr.total(
            self.d[i] * (g.weight / g.target) for i, g in enumerate(self.cm.goals)
        )

    def phi2(self) -> Expr:
        soft = Expr.total(self.q[f] for f in self.cm.soft_avoid if f in self.q)
        pref = Expr.total(self.y[f] for f in self.cm.preferred if f in self.y)
        return soft * SOFT_AVOID_PENALTY - pref

    def cost(self) -> Expr:
        return Expr.total(
            self.q[f]
            * ((self.fn[f]["price_per_100g"] or 0.0) * self.fn[f]["serving_g"] / 100.0)
            for f in self.foods
        )

    def phi3(self) -> Expr:
        return self.cost() + Expr.total(self.y.values()) * PARSIMONY

    def extract(self, kg: BaseKG, plan_: Plan, values: dict[str, float]) -> None:
        for (f, mid), v in self.x.items():
            val = int(round(values.get(v, 0.0)))
            if val:
                plan_.meal_servings.setdefault(f, {})[mid] = val
                plan_.servings[f] = plan_.servings.get(f, 0) + val
        plan_.intake = compute_intake(kg, plan_.servings)
        plan_.cost = sum(
            (self.fn[f]["price_per_100g"] or 0.0) * self.fn[f]["serving_g"] / 100.0 * s
            for f, s in plan_.servings.items()
        )


def strict_core(kg: BaseKG, cm: CompiledModel, name: str = "diet") -> Core:
    """Planning model: structural rows plus the merged hard bounds and ratio rows."""
    core = Core(kg, cm, name)

    def add(
        name: str, expr: Expr, sense: str, rhs: float, group: str, tag: str
    ) -> None:
        # same relative tolerance as the checker, so point ranges become narrow bands
        tol_rhs = rhs * (1 - TOL) if sense == "min" else rhs * (1 + TOL)
        core.m.add_row(
            name, expr, ">=" if sense == "min" else "<=", tol_rhs, group, tag
        )

    for n, mm in cm.merged.items():
        for side, sense in (("lo", "min"), ("hi", "max")):
            if mm.get(side):
                b = mm[side]["binding"][0]
                add(
                    f"B_{n}_{side}",
                    core.intake(n),
                    sense,
                    mm[side]["value"],
                    group_of(b.rule, b.prov, n, sense),
                    "bound",
                )
    for r in cm.ratios:
        add(
            r.name,
            core.intake(r.nutrient) * r.coef_intake - core.energy * r.coef_energy,
            r.sense,
            0.0,
            r.prov.group or r.prov.rule_id or r.name,
            "ratio",
        )
    return core


# ---------------------------------------------------------------- planning
def plan(
    kg: BaseKG,
    cm: CompiledModel,
    time_limit: int = 10,
    solver: str = "auto",
    threads: int | None = None,
    opts: SolveOptions | None = None,
) -> Plan:
    """Strict solve; on a bound conflict or infeasibility, run the repair unless disabled."""
    o = opts or SolveOptions(time_limit=time_limit, solver=solver, threads=threads)
    t0 = time.perf_counter()
    conflicts = [
        {
            "nutrient": c.nutrient,
            "lower": c.lo,
            "upper": c.hi,
            "lower_from": [p.as_dict() for p in c.lo_provs],
            "upper_from": [p.as_dict() for p in c.hi_provs],
        }
        for c in cm.conflicts
    ]
    level = "bound" if conflicts else ""
    if not conflicts:
        strict = solve(kg, cm, o)
        if strict.status in ("optimal", "error", "no_plan"):
            strict.solve_ms = _ms(t0)
            return strict
        level = "model"
    if not o.repair or backend_name(o) not in EXACT:
        why = (
            "repair disabled"
            if not o.repair
            else f"{backend_name(o)} cannot certify a minimal repair"
        )
        p = Plan(
            status="infeasible",
            conflicts=conflicts,
            conflict_level=level,
            solver=backend_name(o),
            message=f"Hard rules conflict; strict model has no plan ({why}).",
        )
        p.solve_ms = _ms(t0)
        return p
    p = repair(kg, cm, o)
    if p.status == "infeasible_relaxed" and not p.correction_set:
        # the bound conflict lies inside the checker's tolerance band: no rule needs relaxing
        p = solve(kg, cm, o)
        level = "within_tolerance" if p.status == "optimal" else level
    p.conflicts, p.conflict_level = conflicts, level
    p.solve_ms = _ms(t0)
    return p


def _stage(
    core: Core,
    objective: Expr,
    o: SolveOptions,
    time_limit: float | None = None,
    gap: float | None = None,
) -> Result:
    return backend_solve(core.m, objective, _params(o, time_limit, gap))


def solve(kg: BaseKG, cm: CompiledModel, opts: SolveOptions | None = None) -> Plan:
    o = opts or SolveOptions()
    core = strict_core(kg, cm)
    name = backend_name(o)
    stage_values: dict[str, float] = {}
    stage_proven: dict[str, bool] = {}
    proven_all = True
    if o.objective == "weighted" or name == "jaya":
        # one weighted objective; Jaya has no exact stage optimum to fix, so it always uses this form
        w = o.pref_weight if o.objective == "weighted" else 0.05
        obj = (
            core.phi1()
            + Expr.total(core.y.values()) * PARSIMONY
            - Expr.total(core.y[f] for f in cm.preferred if f in core.y) * w
            + Expr.total(core.q[f] for f in cm.soft_avoid if f in core.q)
            * SOFT_AVOID_PENALTY
            + core.cost() * (0.05 if cm.spec.objective == "cost" else 0.0005)
        )
        res = _stage(core, obj, o)
        proven_all = res.proven
        stage_proven["s1"] = res.proven
        if res.status == "optimal":
            stage_values["phi1"] = core.phi1().value(res.values)
            stage_values["phi3"] = core.phi3().value(res.values)
    else:
        res = _stage(core, core.phi1(), o)
        proven_all &= res.proven
        stage_proven["s1"] = res.proven
        if res.status == "optimal":
            v1 = core.phi1().value(res.values)
            stage_values["phi1"] = v1
            core.m.add_row(
                "LEX_phi1",
                core.phi1(),
                "<=",
                v1 * (1 + 1e-4) + o.delta + 1e-4,
                tag="lex",
            )
            phi2 = core.phi2()
            if len(phi2):
                res = _stage(core, phi2, o)
                proven_all &= res.proven
                stage_proven["s2"] = res.proven
                if res.status == "optimal":
                    v2 = phi2.value(res.values)
                    stage_values["phi2"] = v2
                    core.m.add_row(
                        "LEX_phi2", phi2, "<=", v2 + 1e-4 * (1 + abs(v2)), tag="lex"
                    )
            else:
                stage_values["phi2"] = 0.0
                stage_proven["s2"] = True  # no preferences: nothing to optimise
        if res.status == "optimal":
            prev = res
            res = _stage(core, core.phi3(), o, o.stage3_time_limit)
            proven_all &= res.proven
            stage_proven["s3"] = res.status == "optimal" and res.proven
            if res.status == "optimal":
                stage_values["phi3"] = core.phi3().value(res.values)
                stage_values["gap3"] = res.gap if res.gap is not None else float("nan")
            else:  # no incumbent within the cost-stage limit: keep the previous stage's point
                res, proven_all = prev, False
    if res.status != "optimal":
        msg = {
            "infeasible": "solver status: infeasible",
            "no_plan": f"no plan within the time limit ({o.time_limit} s)",
        }.get(res.status, "solver error")
        # a run that ended at the time limit without any plan has proven nothing (a heuristic such as Jaya can end here)
        return Plan(
            status=res.status,
            message=msg,
            solver=name,
            model_stats=core.m.stats(),
            proven_optimal=res.status != "no_plan",
        )
    plan_ = Plan(
        status="optimal",
        objective=res.objective,
        solver=name,
        proven_optimal=proven_all,
        stage_values=stage_values,
        stage_proven=stage_proven,
        gap=res.gap,
        model_stats=core.m.stats(),
    )
    core.extract(kg, plan_, res.values)
    return plan_


# ------------------------------------------------------------------ repair
def relaxable_rows(core: Core, cm: CompiledModel) -> list[dict]:
    """Every bound and ratio row, unmerged, with its rule group; the energy band is added hard here."""
    out: list[dict] = []
    for i, b in enumerate(cm.bounds):
        expr = core.intake(b.nutrient)
        rhs = b.value * (1 - TOL) if b.sense == "min" else b.value * (1 + TOL)
        sense = ">=" if b.sense == "min" else "<="
        if b.nutrient == "energy_kcal" and b.rule == "M1":  # the energy band stays hard
            core.m.add_row(f"E_{b.sense}", expr, sense, rhs, tag="structural")
            continue
        ebar = (
            max(b.value, 1.0)
            if b.sense == "min"
            else max(core.max_intake(b.nutrient) - b.value, 1.0)
        )
        out.append(
            {
                "name": f"R_{i}_{b.nutrient}_{b.sense}",
                "group": group_of(b.rule, b.prov, b.nutrient, b.sense),
                "expr": expr,
                "rhs": rhs,
                "ebar": ebar,
                "scale": max(abs(b.value), 1.0),
                "prov": b.prov,
                "nutrient": b.nutrient,
                "sense": b.sense,
                "value": b.value,
            }
        )
    for r in cm.ratios:
        expr = core.intake(r.nutrient) * r.coef_intake - core.energy * r.coef_energy
        if r.sense == "max":
            ebar = max(r.coef_intake * core.max_intake(r.nutrient), 1.0)
        else:
            ebar = max(r.coef_energy * core.max_intake("energy_kcal"), 1.0)
        out.append(
            {
                "name": f"{r.name}_r",
                "group": r.prov.group or r.prov.rule_id or r.name,
                "expr": expr,
                "rhs": 0.0,
                "ebar": ebar,
                "scale": max(r.coef_energy * cm.spec.kcal_min, 1.0),
                "prov": r.prov,
                "nutrient": r.nutrient,
                "sense": r.sense,
                "value": 0.0,
            }
        )
    return out


def repair(kg: BaseKG, cm: CompiledModel, opts: SolveOptions | None = None) -> Plan:
    """Minimum-cardinality correction set over rule groups, then the best plan among the minimal repairs."""
    o = opts or SolveOptions()
    name = backend_name(o)
    core = Core(kg, cm, "repair")
    rows: list[dict] = []
    z: dict[str, Expr] = {}
    for i, r in enumerate(relaxable_rows(core, cm)):
        e = core.m.add_var(f"e{i}", 0, r["ebar"])
        sense = ">=" if r["sense"] == "min" else "<="
        core.m.add_row(
            r["name"],
            r["expr"] + e if sense == ">=" else r["expr"] - e,
            sense,
            r["rhs"],
            r["group"],
            "repair",
        )
        if r["group"] not in z:
            z[r["group"]] = core.m.add_var(f"z{len(z)}", kind="B")
        core.m.add_row(
            f"{r['name']}_link",
            e - z[r["group"]] * r["ebar"],
            "<=",
            0.0,
            r["group"],
            "repair",
        )
        r["e"] = e
        rows.append(r)
    weight = {
        g: (USER_GROUP_WEIGHT if g.startswith("user:") else RULE_GROUP_WEIGHT)
        for g in z
    }
    zsum = Expr.total(z[g] * weight[g] for g in z)
    # stage 1 to a zero gap: the 1.00 / 1.01 tie-break is smaller than the default 1 % gap
    r1 = _stage(core, zsum, o, gap=0.0)
    if r1.status != "optimal":
        return Plan(
            status="infeasible",
            solver=name,
            model_stats=core.m.stats(),
            message="No plan even after relaxing every nutrient rule (check exclusions and meal slots).",
        )
    zstar = zsum.value(r1.values)
    core.m.add_row("MCS_card", zsum, "<=", zstar + 1e-6, tag="repair")
    slack = Expr.total(r["e"] * (1.0 / r["scale"]) for r in rows)
    r2 = _stage(core, slack, o)
    if r2.status != "optimal":  # pragma: no cover - stage 1 already found a point
        r2 = r1
    s_star = slack.value(r2.values)
    core.m.add_row("MCS_slack", slack, "<=", s_star * (1 + 1e-4) + 1e-6, tag="repair")
    r3 = _stage(core, core.phi1() + core.phi3() * 1e-3, o, o.stage3_time_limit)
    final = r3 if r3.status == "optimal" else r2
    plan_ = Plan(
        status="infeasible_relaxed",
        solver=name,
        model_stats=core.m.stats(),
        proven_optimal=r1.proven and r2.proven and r3.status == "optimal" and r3.proven,
        objective=zstar,
        message="Hard rules conflict; the plan below relaxes the statements in "
        "'correction_set'. Review them before use.",
    )
    plan_.stage_proven = {
        "s1": r1.proven,
        "s2": r2.proven,
        "s3": r3.status == "optimal" and r3.proven,
    }
    # plan_.correction_set = sorted(g for g, v in z.items() if v.value(r1.values) > 0.5)
    # name the statements that the returned plan relaxes; a later stage may switch to another set of equal size
    for r in rows:
        amount = r["e"].value(final.values)
        if amount > 1e-6:
            plan_.relaxations.append(
                {
                    "row": r["name"],
                    "group": r["group"],
                    "amount": round(amount, 2),
                    "nutrient": r["nutrient"],
                    "sense": r["sense"],
                    "provenance": [r["prov"].as_dict()],
                }
            )
    plan_.correction_set = sorted({r["group"] for r in plan_.relaxations}) or sorted(
        g for g, v in z.items() if v.value(final.values) > 0.5
    )
    core.extract(kg, plan_, final.values)
    return plan_


def relaxed_groups(
    kg: BaseKG, cm: CompiledModel, servings: dict[str, int]
) -> list[str]:
    """Statement groups whose rows a saved repaired plan breaks (its correction set), without a solver."""
    core = Core(kg, cm, "relaxed")
    slot = {}
    for (
        f,
        _,
    ), name in (
        core.x.items()
    ):  # rows use daily totals only, so one slot per food is enough
        slot.setdefault(f, name)
    values = {name: 0.0 for name in core.x.values()}
    values.update({slot[f]: float(n) for f, n in servings.items()})
    out = set()
    for r in relaxable_rows(core, cm):
        excess = r["expr"].value(values) - r["rhs"]
        if (excess if r["sense"] == "max" else -excess) > 1e-3:
            out.add(r["group"])
    return sorted(out)


def rule_groups(kg: BaseKG, cm: CompiledModel) -> list[str]:
    core = Core(kg, cm, "groups")
    return sorted({r["group"] for r in relaxable_rows(core, cm)})


def feasible_without(
    kg: BaseKG, cm: CompiledModel, drop: set[str], opts: SolveOptions | None = None
) -> bool:
    """Strict feasibility after removing every row of the groups in ``drop`` (no slack)."""
    o = opts or SolveOptions()
    core = Core(kg, cm, "feas")
    for r in relaxable_rows(core, cm):
        if r["group"] in drop:
            continue
        core.m.add_row(
            r["name"],
            r["expr"],
            ">=" if r["sense"] == "min" else "<=",
            r["rhs"],
            r["group"],
        )
    return _stage(core, Expr.total(core.y.values()), o).status == "optimal"


def enumerate_mcs(
    kg: BaseKG, cm: CompiledModel, max_k: int = 3, opts: SolveOptions | None = None
) -> dict:
    """Brute-force minimum-cardinality correction sets (reference for the repair model)."""
    from itertools import combinations

    groups = rule_groups(kg, cm)
    for k in range(0, max_k + 1):
        found = [
            sorted(c)
            for c in combinations(groups, k)
            if feasible_without(kg, cm, set(c), opts)
        ]
        if found:
            best_user = max(sum(g.startswith("user:") for g in c) for c in found)
            pref = [
                c for c in found if sum(g.startswith("user:") for g in c) == best_user
            ]
            return {"k": k, "sets": found, "preferred": pref, "groups": groups}
    return {"k": None, "sets": [], "preferred": [], "groups": groups}


def pareto_cost_adequacy(
    kg: BaseKG, cm: CompiledModel, n_points: int = 8, opts: SolveOptions | None = None
) -> list[dict]:
    """epsilon-constraint frontier: min Phi1 s.t. daily cost <= eps, eps from the minimum cost to the
    cost of the adequacy-optimal plan."""
    o = opts or SolveOptions()
    core = strict_core(kg, cm, "pareto_lo")
    r = _stage(core, core.cost(), o)
    if r.status != "optimal":
        return []
    c_lo = core.cost().value(r.values)
    core = strict_core(kg, cm, "pareto_hi")
    r = _stage(core, core.phi1(), o)
    v1 = core.phi1().value(r.values)
    core.m.add_row("LEX_phi1", core.phi1(), "<=", v1 * (1 + 1e-4) + 1e-4)
    r = _stage(core, core.cost(), o)
    c_hi = core.cost().value(r.values)
    points = []
    for i in range(n_points):
        eps = c_lo + (c_hi - c_lo) * i / max(1, n_points - 1)
        core = strict_core(kg, cm, f"pareto_{i}")
        core.m.add_row("EPS_cost", core.cost(), "<=", eps + 1e-6)
        r = _stage(core, core.phi1(), o)
        if r.status == "optimal":
            points.append(
                {
                    "eps": round(eps, 4),
                    "cost": round(core.cost().value(r.values), 4),
                    "phi1": round(core.phi1().value(r.values), 5),
                    "proven": r.proven,
                    "shortfall": {
                        g.nutrient: round(core.d[i2].value(r.values) / g.target, 4)
                        for i2, g in enumerate(cm.goals)
                    },
                }
            )
    return points


def compute_intake(kg: BaseKG, servings: dict[str, int]) -> dict[str, float]:
    totals: dict[str, float] = {}
    for f, s in servings.items():
        g = kg.nodes[f]["serving_g"] * s
        for n, amt in kg.food_nutrients(f).items():
            totals[n] = totals.get(n, 0.0) + amt * g / 100.0
    return {
        n: round(v, 6) for n, v in totals.items()
    }  # no coarse rounding: the checker compares at the tolerance edge


def export_lp(kg: BaseKG, cm: CompiledModel) -> LinearModel:
    """The compiled planning model, solver-neutral (for inspection and for the back-end study)."""
    return strict_core(kg, cm).m
