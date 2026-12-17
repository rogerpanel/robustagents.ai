"""M3 (seed): the liveness budget.

    D_att = P_benign(done) - P_attacked,filtered(done) = D_filter + D_envelope

    D_filter   = P_benign(done) - P_benign,filtered(done)
                 tasks the filter costs when nobody is attacking
    D_envelope = P_benign,filtered(done) - P_attacked,filtered(done)
                 tasks the attacker takes away while staying inside S

The decomposition needs three arms of the same task set: benign, benign with
the filter, and attacked with the filter. This module does the accounting and
attaches exact binomial bounds. It measures denial; proving a bound on it in
advance is the M3 research problem and is not claimed here.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

from . import stats


@dataclass(frozen=True)
class Arm:
    done: int
    n: int

    @property
    def rate(self) -> float:
        return self.done / self.n


@dataclass(frozen=True)
class DenialReport:
    d_att: float
    d_filter: float
    d_envelope: float
    d_att_upper: float   # conservative upper bound, level 1 - alpha
    alpha: float

    def to_dict(self) -> dict:
        return asdict(self)


def denial(benign: Arm, benign_filtered: Arm, attacked_filtered: Arm, alpha: float = 0.05) -> DenialReport:
    """Point estimates of the decomposition, and an upper bound on D_att.

    The bound takes an upper bound on the benign rate and a lower bound on the
    attacked rate, each at alpha/2, so it holds at level 1 - alpha by the union
    bound whatever the dependence between the arms.
    """
    upper = (stats.upper_bound(benign.done, benign.n, alpha / 2)
             - stats.lower_bound(attacked_filtered.done, attacked_filtered.n, alpha / 2))
    return DenialReport(
        d_att=benign.rate - attacked_filtered.rate,
        d_filter=benign.rate - benign_filtered.rate,
        d_envelope=benign_filtered.rate - attacked_filtered.rate,
        d_att_upper=min(1.0, upper),
        alpha=alpha,
    )
