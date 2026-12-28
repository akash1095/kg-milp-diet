"""Solver back ends for the neutral ``LinearModel``.

  highs   HiGHS (MILP, branch and bound) through PuLP
  cbc     COIN-OR CBC (MILP) through PuLP
  cpsat   OR-Tools CP-SAT (constraint programming with clause learning). CP-SAT needs integer
          coefficients, so every row is scaled and rounded conservatively: for a "<=" row each
          coefficient is rounded up and the right-hand side down; for ">=" the reverse. With
          non-negative variables, any point that meets a rounded row meets the original row, so
          soundness is kept; a small part of the feasible region can be lost.
  jaya    Jaya population heuristic (Rao, 2016) on the same rows, handled as penalties. It gives
          no optimality or feasibility proof; its plans are only as good as the independent check.

Every back end returns a ``Result`` with values for all variables of the model.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from .lp import Expr, LinearModel

EXACT = ("highs", "cbc", "cpsat")
BACKENDS = EXACT + ("jaya",)


@dataclass
class SolverParams:
    backend: str = "highs"
    time_limit: float = 10.0
    gap: float = 0.01
    threads: int | None = 1
    seed: int = 0


@dataclass
class Result:
    status: str                       # optimal | infeasible | no_plan | error
    values: dict[str, float] = field(default_factory=dict)
    objective: float | None = None
    proven: bool = False              # optimality proven within the gap
    gap: float | None = None
    ms: float = 0.0
    info: dict = field(default_factory=dict)


def available() -> list[str]:
    out = []
    try:
        import pulp
        have = pulp.listSolvers(onlyAvailable=True)
        if "HiGHS" in have:
            out.append("highs")
        if "PULP_CBC_CMD" in have:
            out.append("cbc")
    except ImportError:  # pragma: no cover
        pass
    try:
        import ortools  # noqa: F401
        out.append("cpsat")
    except ImportError:  # pragma: no cover
        pass
    return out + ["jaya"]


def solve(model: LinearModel, objective: Expr, p: SolverParams) -> Result:
    t0 = time.perf_counter()
    if p.backend in ("highs", "cbc"):
        res = _solve_pulp(model, objective, p)
    elif p.backend == "cpsat":
        res = _solve_cpsat(model, objective, p)
    elif p.backend == "jaya":
        res = _solve_jaya(model, objective, p)
    else:
        raise ValueError(f"unknown back end {p.backend!r}; choose from {BACKENDS}")
    res.ms = round((time.perf_counter() - t0) * 1000, 1)
    return res


# ------------------------------------------------------------------ PuLP (HiGHS, CBC)
def _solve_pulp(model: LinearModel, objective: Expr, p: SolverParams) -> Result:
    import pulp
    prob = pulp.LpProblem(model.name, pulp.LpMinimize)
    cat = {"I": "Integer", "B": "Binary", "C": "Continuous"}
    pv = {}
    for i, v in enumerate(model.vars.values()):
        ub = None if math.isinf(v.ub) else v.ub
        pv[v.name] = pulp.LpVariable(f"v{i}", v.lb, ub, cat=cat[v.kind])

    def lin(e: Expr):
        return pulp.LpAffineExpression([(pv[k], c) for k, c in e.terms.items()], constant=e.const)

    for j, r in enumerate(model.rows):
        e = lin(r.expr)
        prob.addConstraint((e <= r.rhs) if r.sense == "<=" else (e >= r.rhs), f"r{j}")
    prob.setObjective(lin(objective) if len(objective) else pulp.lpSum(0 * v for v in list(pv.values())[:1]))
    if p.backend == "highs":
        engine = pulp.HiGHS(msg=False, timeLimit=p.time_limit, gapRel=p.gap, threads=p.threads)
    else:
        engine = _cbc_engine()(msg=False, timeLimit=p.time_limit, gapRel=p.gap, threads=p.threads)
    try:
        prob.solve(engine)
    except pulp.PulpSolverError as exc:  # pragma: no cover
        return Result("error", info={"message": str(exc)})
    st = pulp.LpStatus[prob.status]
    vals = {n: (x.value() if x.value() is not None else None) for n, x in pv.items()}
    if st == "Infeasible":
        return Result("infeasible")
    if st != "Optimal" or any(v is None for v in vals.values()):
        return Result("no_plan" if st in ("Not Solved", "Optimal") else "error", info={"pulp_status": st})
    proven = prob.sol_status == pulp.LpSolutionOptimal
    line = getattr(engine, "status_line", "")
    if p.backend == "cbc" and line.startswith("Stopped") and "time" not in line.lower():
        proven = True       # CBC stopped on the relative gap: optimal within the requested gap
    gap = None
    hm = getattr(prob, "solverModel", None)
    if hm is not None and hasattr(hm, "getInfo"):
        try:
            gap = float(hm.getInfo().mip_gap)
        except Exception:  # pragma: no cover
            gap = None
    if proven and gap is not None and gap > p.gap + 1e-9:
        proven = False
    vals = {n: _clean(model.vars[n].kind, x) for n, x in vals.items()}
    return Result("optimal", vals, objective.value(vals), proven, gap)


def _cbc_engine():
    """PULP_CBC_CMD that keeps CBC's status line, to tell a gap stop from a time-limit stop."""
    import pulp

    class _CBC(pulp.PULP_CBC_CMD):
        status_line = ""

        def get_status(self, filename):
            with open(filename) as fh:
                self.status_line = fh.readline().strip()
            return super().get_status(filename)

    return _CBC


def _clean(kind: str, x: float) -> float:
    return float(round(x)) if kind in ("I", "B") else float(x)


# ------------------------------------------------------------------ CP-SAT
CONT_SCALE = 100.0          # a continuous variable v is the integer V / CONT_SCALE
ROW_PRECISION = 1e6         # smallest coefficient of a row is scaled to at least this many units
MAX_ROW_SCALE = 1e12
INT_LIMIT = 2 ** 62


def _row_scale(coefs: list[float]) -> float:
    small = min((abs(c) for c in coefs if c != 0.0), default=1.0)
    k = 10 ** math.ceil(math.log10(max(1.0, ROW_PRECISION / small)))
    return float(min(k, MAX_ROW_SCALE))


def _solve_cpsat(model: LinearModel, objective: Expr, p: SolverParams) -> Result:
    from ortools.sat.python import cp_model
    m = cp_model.CpModel()
    iv = {}
    unit = {}
    for v in model.vars.values():
        if v.lb < 0:
            raise ValueError("CP-SAT back end: conservative rounding assumes non-negative variables")
        if v.kind in ("I", "B"):
            ub = int(v.ub) if not math.isinf(v.ub) else 10 ** 6
            iv[v.name] = m.NewIntVar(int(math.ceil(v.lb)), ub, v.name)
            unit[v.name] = 1.0
        else:
            ub = int(math.ceil(v.ub * CONT_SCALE)) if not math.isinf(v.ub) else 10 ** 9
            iv[v.name] = m.NewIntVar(int(math.floor(v.lb * CONT_SCALE)), ub, v.name)
            unit[v.name] = 1.0 / CONT_SCALE      # value of one integer step
    worst_rel = 0.0
    for r in model.rows:
        eff = {k: c * unit[k] for k, c in r.expr.terms.items()}
        if not eff:
            continue
        k = _row_scale(list(eff.values()))
        if r.sense == "<=":
            co = {n: math.ceil(c * k) for n, c in eff.items()}
            rhs = math.floor(r.rhs * k + 1e-9)
        else:
            co = {n: math.floor(c * k) for n, c in eff.items()}
            rhs = math.ceil(r.rhs * k - 1e-9)
        bound = sum(abs(c) * max(abs(model.vars[n].ub) if not math.isinf(model.vars[n].ub) else 1e9,
                                 1.0) / unit[n] for n, c in co.items())
        if bound > INT_LIMIT or abs(rhs) > INT_LIMIT:
            raise OverflowError(f"CP-SAT row {r.name}: scaled coefficients too large")
        for n, c in eff.items():
            if c:
                worst_rel = max(worst_rel, abs(co[n] / k - c) / abs(c))
        e = sum(c * iv[n] for n, c in co.items() if c)
        m.Add(e <= rhs if r.sense == "<=" else e >= rhs)
    obj_eff = {n: c * unit[n] for n, c in objective.terms.items()}
    ko = _row_scale(list(obj_eff.values())) if obj_eff else 1.0
    ko = min(ko, 1e9)
    if obj_eff:
        m.Minimize(sum(round(c * ko) * iv[n] for n, c in obj_eff.items() if round(c * ko)))
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds = float(p.time_limit)
    s.parameters.num_workers = max(1, p.threads or 1)
    s.parameters.relative_gap_limit = p.gap
    s.parameters.random_seed = p.seed
    st = s.Solve(m)
    info = {"cpsat_status": s.StatusName(st), "max_rel_rounding": worst_rel}
    if st == cp_model.INFEASIBLE:
        return Result("infeasible", info=info)
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return Result("no_plan", info=info)
    vals = {n: s.Value(x) * unit[n] for n, x in iv.items()}
    proven = st == cp_model.OPTIMAL
    gap = None
    if obj_eff:
        ov, bd = s.ObjectiveValue(), s.BestObjectiveBound()
        gap = abs(ov - bd) / max(1e-9, abs(ov)) if ov else 0.0
        proven = proven or gap <= p.gap + 1e-9
    return Result("optimal", vals, objective.value(vals), proven, gap, info=info)


# ------------------------------------------------------------------ Jaya heuristic
def _solve_jaya(model: LinearModel, objective: Expr, p: SolverParams, pop: int = 40) -> Result:
    """Jaya (Rao 2016) over the integer variables; binaries and continuous goal slacks are derived.

    Needs ``model.meta`` from the planning builder: ``x`` (decision integers), ``y_of`` (binary
    -> its integers), ``d_rows`` (continuous slack -> its goal row). Rows are penalties.
    """
    import numpy as np
    meta = model.meta
    if "x" not in meta:
        return Result("error", info={"message": "jaya needs a planning model (meta.x)"})
    rng = np.random.default_rng(p.seed)
    names = list(model.vars)
    idx = {n: i for i, n in enumerate(names)}
    xs = [idx[n] for n in meta["x"]]
    ub = np.array([model.vars[names[i]].ub for i in xs], dtype=float)
    n_rows = len(model.rows)
    A = np.zeros((n_rows, len(names)))
    b = np.zeros(n_rows)
    sign = np.ones(n_rows)
    for j, r in enumerate(model.rows):
        for k, c in r.expr.terms.items():
            A[j, idx[k]] = c
        b[j] = r.rhs
        sign[j] = 1.0 if r.sense == "<=" else -1.0
    scale = np.maximum(1.0, np.abs(b))
    c_obj = np.zeros(len(names))
    for k, c in objective.terms.items():
        c_obj[idx[k]] = c
    y_of = [(idx[y], [idx[x] for x in xl]) for y, xl in meta.get("y_of", {}).items()]
    d_rows = [(idx[dn], model.rows[j], j) for dn, j in meta.get("d_rows", {}).items()]
    penalty = 1e3

    def full(xv: "np.ndarray") -> "np.ndarray":
        v = np.zeros(len(names))
        v[xs] = xv
        for yi, xl in y_of:
            v[yi] = 1.0 if v[xl].sum() > 0 else 0.0
        for di, row, j in d_rows:      # goal row: intake + d >= target  ->  d = max(0, target - intake)
            v[di] = 0.0
            v[di] = max(0.0, b[j] - A[j] @ v)
        return v

    def fitness(xv):
        v = full(xv)
        viol = np.maximum(0.0, sign * (A @ v - b)) / scale
        tv = float(viol.sum())
        return float(c_obj @ v) + penalty * tv, tv, v

    def rand_individual():
        xv = np.zeros(len(xs))
        on = rng.random(len(xs)) < min(1.0, 10.0 / max(1, len(xs)))
        xv[on] = rng.integers(1, np.maximum(2, ub[on] + 1))
        return np.minimum(xv, ub)

    P = [rand_individual() for _ in range(pop)]
    F = [fitness(x) for x in P]
    t_end = time.perf_counter() + p.time_limit
    gens = 0
    while time.perf_counter() < t_end and gens < 5000:
        gens += 1
        best = min(range(pop), key=lambda i: F[i][0])
        worst = max(range(pop), key=lambda i: F[i][0])
        xb, xw = P[best], P[worst]
        for i in range(pop):
            r1, r2 = rng.random(len(xs)), rng.random(len(xs))
            cand = P[i] + r1 * (xb - np.abs(P[i])) - r2 * (xw - np.abs(P[i]))
            cand = np.clip(np.rint(cand), 0, ub)
            fc = fitness(cand)
            if fc[0] < F[i][0]:
                P[i], F[i] = cand, fc
    feas = [i for i in range(pop) if F[i][1] <= 1e-9]
    info = {"generations": gens, "feasible_in_population": len(feas)}
    if not feas:
        return Result("no_plan", info=info)
    i = min(feas, key=lambda k: F[k][0])
    v = F[i][2]
    vals = {n: float(v[idx[n]]) for n in names}
    return Result("optimal", vals, objective.value(vals), proven=False, gap=None, info=info)
