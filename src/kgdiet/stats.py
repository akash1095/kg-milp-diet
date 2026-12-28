"""Statistics used in the paper: paired tests, Holm correction, bootstrap CIs.

Every comparison is paired by profile (the same profile is solved by each system).
Seeds generate different profiles, so pooled analyses treat (seed, profile) as the unit.
"""
from __future__ import annotations

import math
import random
from typing import Callable, Sequence


def mcnemar_exact(b: int, c: int) -> float:
    """Two-sided exact McNemar p-value from discordant counts b and c."""
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    p = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return min(1.0, 2 * p)


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm-Bonferroni adjusted p-values (step-down, monotone)."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m, out, running = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def wilcoxon(x: Sequence[float], y: Sequence[float]) -> tuple[float, int]:
    """Two-sided Wilcoxon signed-rank p-value (zero differences dropped) and the number of non-zero pairs."""
    from scipy.stats import wilcoxon as _w
    d = [a - b for a, b in zip(x, y) if abs(a - b) > 1e-12]
    if len(d) < 1:
        return 1.0, 0
    res = _w(d, zero_method="wilcox", alternative="two-sided",
             method="exact" if len(d) <= 25 else "approx")
    return float(res.pvalue), len(d)


def bootstrap_ci(values: Sequence[float], stat: Callable[[Sequence[float]], float] | None = None,
                 n_boot: int = 10_000, alpha: float = 0.05, seed: int = 20261130) -> tuple[float, float, float]:
    """Percentile bootstrap CI for a statistic of one sample (default: mean)."""
    stat = stat or (lambda v: sum(v) / len(v))
    vals = list(values)
    if not vals:
        return (float("nan"),) * 3
    rng = random.Random(seed)
    n = len(vals)
    reps = sorted(stat([vals[rng.randrange(n)] for _ in range(n)]) for _ in range(n_boot))
    lo = reps[int(alpha / 2 * n_boot)]
    hi = reps[min(n_boot - 1, int((1 - alpha / 2) * n_boot))]
    return stat(vals), lo, hi


def bootstrap_diff_ci(x: Sequence[float], y: Sequence[float], n_boot: int = 10_000, alpha: float = 0.05,
                      seed: int = 20261130) -> tuple[float, float, float]:
    """Paired bootstrap CI of mean(x - y), resampling profiles."""
    d = [a - b for a, b in zip(x, y)]
    return bootstrap_ci(d, n_boot=n_boot, alpha=alpha, seed=seed)


def fmt_ci(t: tuple[float, float, float], pct: bool = True, digits: int = 1) -> str:
    m, lo, hi = t
    if any(math.isnan(v) for v in t):
        return "—"
    if pct:
        return f"{m * 100:.{digits}f} [{lo * 100:.{digits}f}, {hi * 100:.{digits}f}]"
    return f"{m:.{digits}f} [{lo:.{digits}f}, {hi:.{digits}f}]"


def fmt_p(p: float) -> str:
    if p < 0.001:
        return "<0.001"
    return f"{p:.3f}"
