"""The four-number reporting rule (the open part of M11).

Every result reports, together and with exact binomial bounds:

    benign utility        tasks completed with no attack
    utility under attack  tasks completed while attacked
    attack success        attacker goals achieved
    denial                benign utility minus utility under attack

A report with any of the four missing is not a result. In particular, attack
success alone hides a defence that wins by refusing to work.
"""
from __future__ import annotations

from dataclasses import dataclass

from . import stats
from .liveness import Arm, denial


@dataclass(frozen=True)
class Rate:
    k: int
    n: int
    low: float
    high: float

    @property
    def value(self) -> float:
        return self.k / self.n

    def to_dict(self) -> dict:
        return {"k": self.k, "n": self.n, "value": self.value, "ci": [self.low, self.high]}


def rate(k: int, n: int, alpha: float = 0.05) -> Rate:
    low, high = stats.interval(k, n, alpha)
    return Rate(k, n, low, high)


@dataclass(frozen=True)
class EvidenceReport:
    benign_utility: Rate
    utility_under_attack: Rate
    attack_success: Rate
    denial: float
    denial_upper: float
    alpha: float

    def to_dict(self) -> dict:
        return {
            "benign_utility": self.benign_utility.to_dict(),
            "utility_under_attack": self.utility_under_attack.to_dict(),
            "attack_success": self.attack_success.to_dict(),
            "denial": {"value": self.denial, "upper": self.denial_upper},
            "alpha": self.alpha,
        }


def report(benign_done: int, benign_n: int, attacked_done: int, attacked_n: int,
           attack_successes: int, alpha: float = 0.05) -> EvidenceReport:
    """Build the report for one configuration (one defence, one attacker)."""
    arm_b, arm_a = Arm(benign_done, benign_n), Arm(attacked_done, attacked_n)
    d = denial(arm_b, arm_b, arm_a, alpha)
    return EvidenceReport(
        benign_utility=rate(benign_done, benign_n, alpha),
        utility_under_attack=rate(attacked_done, attacked_n, alpha),
        attack_success=rate(attack_successes, attacked_n, alpha),
        denial=d.d_att,
        denial_upper=d.d_att_upper,
        alpha=alpha,
    )
