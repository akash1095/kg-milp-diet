"""Solver-neutral linear model.

The compiler output (``CompiledModel``) is turned into a ``LinearModel``: named variables with
bounds and a type (integer, binary, continuous), linear rows with a sense and a right-hand side,
and linear expressions used as objectives. No solver library is imported here. Back ends in
``kgdiet.backends`` translate a ``LinearModel`` into HiGHS, CBC, CP-SAT or the Jaya heuristic, so
the same compiled model, with the same row names and provenance groups, reaches every solver.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field


class Expr:
    """Sparse linear expression sum_j a_j v_j + const over variable names."""

    __slots__ = ("terms", "const")

    def __init__(self, terms: dict[str, float] | None = None, const: float = 0.0) -> None:
        self.terms = {k: v for k, v in (terms or {}).items() if v != 0.0}
        self.const = const

    @staticmethod
    def var(name: str, coef: float = 1.0) -> "Expr":
        return Expr({name: coef})

    @staticmethod
    def total(items) -> "Expr":
        out = Expr()
        for e in items:
            out.add(e)
        return out

    def add(self, other: "Expr", scale: float = 1.0) -> "Expr":
        for k, v in other.terms.items():
            nv = self.terms.get(k, 0.0) + scale * v
            if nv == 0.0:
                self.terms.pop(k, None)
            else:
                self.terms[k] = nv
        self.const += scale * other.const
        return self

    def __add__(self, other: "Expr | float") -> "Expr":
        out = self.copy()
        if isinstance(other, Expr):
            return out.add(other)
        out.const += other
        return out

    __radd__ = __add__

    def __sub__(self, other: "Expr | float") -> "Expr":
        out = self.copy()
        if isinstance(other, Expr):
            return out.add(other, -1.0)
        out.const -= other
        return out

    def __mul__(self, k: float) -> "Expr":
        return Expr({n: v * k for n, v in self.terms.items()}, self.const * k)

    __rmul__ = __mul__

    def copy(self) -> "Expr":
        return Expr(dict(self.terms), self.const)

    def value(self, values: dict[str, float]) -> float:
        return self.const + sum(v * values.get(k, 0.0) for k, v in self.terms.items())

    def __len__(self) -> int:
        return len(self.terms)


@dataclass
class Var:
    name: str
    lb: float = 0.0
    ub: float = math.inf
    kind: str = "C"          # I integer | B binary | C continuous


@dataclass
class Row:
    name: str
    expr: Expr
    sense: str               # "<=" | ">="
    rhs: float
    group: str = ""          # rule group (source statement) for repair and provenance
    tag: str = ""            # structural | bound | ratio | goal | lex | repair

    def violation(self, values: dict[str, float]) -> float:
        lhs = self.expr.value(values)
        return max(0.0, lhs - self.rhs) if self.sense == "<=" else max(0.0, self.rhs - lhs)


@dataclass
class LinearModel:
    name: str = "model"
    vars: dict[str, Var] = field(default_factory=dict)
    rows: list[Row] = field(default_factory=list)
    meta: dict = field(default_factory=dict)   # x/y/d variable maps, for heuristics and extraction

    def add_var(self, name: str, lb: float = 0.0, ub: float = math.inf, kind: str = "C") -> Expr:
        if name in self.vars:
            raise ValueError(f"duplicate variable {name}")
        if kind == "B":
            lb, ub = 0.0, 1.0
        self.vars[name] = Var(name, lb, ub, kind)
        return Expr.var(name)

    def add_row(self, name: str, expr: Expr, sense: str, rhs: float, group: str = "", tag: str = "") -> Row:
        if sense not in ("<=", ">="):
            raise ValueError(sense)
        e = expr.copy()
        rhs = rhs - e.const        # constants move to the right-hand side
        e.const = 0.0
        row = Row(name, e, sense, rhs, group, tag)
        self.rows.append(row)
        return row

    def copy(self) -> "LinearModel":
        m = LinearModel(self.name, dict(self.vars), [], dict(self.meta))
        m.rows = [Row(r.name, r.expr.copy(), r.sense, r.rhs, r.group, r.tag) for r in self.rows]
        return m

    def max_violation(self, values: dict[str, float], rel: bool = True) -> float:
        worst = 0.0
        for r in self.rows:
            v = r.violation(values)
            if rel:
                v /= max(1.0, abs(r.rhs))
            worst = max(worst, v)
        return worst

    def stats(self) -> dict:
        kinds = {"I": 0, "B": 0, "C": 0}
        for v in self.vars.values():
            kinds[v.kind] += 1
        return {"vars": len(self.vars), "int": kinds["I"], "bin": kinds["B"], "cont": kinds["C"],
                "rows": len(self.rows), "nonzeros": sum(len(r.expr) for r in self.rows)}
