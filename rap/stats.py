"""Exact binomial (Clopper-Pearson) bounds, with no dependencies.

The reporting rule states a zero-violation result as an upper bound, never as
"0%". For zero failures in n trials the one-sided 95% bound is 1 - 0.05**(1/n),
which is about 3/n.
"""
from __future__ import annotations

import math


def _log_pmf(k: int, n: int, p: float) -> float:
    return (math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)
            + k * math.log(p) + (n - k) * math.log1p(-p))


def binom_cdf(k: int, n: int, p: float) -> float:
    """P[X <= k] for X ~ Binomial(n, p)."""
    if k < 0:
        return 0.0
    if k >= n:
        return 1.0
    if p <= 0.0:
        return 1.0
    if p >= 1.0:
        return 0.0
    return min(1.0, math.fsum(math.exp(_log_pmf(i, n, p)) for i in range(k + 1)))


def _bisect(f, target: float) -> float:
    """Root of a decreasing function f on [0, 1]."""
    lo, hi = 0.0, 1.0
    for _ in range(100):
        mid = (lo + hi) / 2
        if f(mid) > target:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


def upper_bound(k: int, n: int, alpha: float = 0.05) -> float:
    """One-sided upper confidence bound on p, at level 1 - alpha."""
    _check(k, n, alpha)
    if k == n:
        return 1.0
    return _bisect(lambda p: binom_cdf(k, n, p), alpha)


def lower_bound(k: int, n: int, alpha: float = 0.05) -> float:
    """One-sided lower confidence bound on p, at level 1 - alpha."""
    _check(k, n, alpha)
    if k == 0:
        return 0.0
    # P[X >= k] = alpha  is the same as  P[X <= k-1] = 1 - alpha.
    return _bisect(lambda p: binom_cdf(k - 1, n, p), 1.0 - alpha)


def interval(k: int, n: int, alpha: float = 0.05) -> tuple[float, float]:
    """Two-sided Clopper-Pearson interval at level 1 - alpha."""
    return lower_bound(k, n, alpha / 2), upper_bound(k, n, alpha / 2)


def _check(k: int, n: int, alpha: float) -> None:
    if n <= 0 or not 0 <= k <= n:
        raise ValueError(f"need 0 <= k <= n and n > 0, got k={k}, n={n}")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be in (0, 1)")
