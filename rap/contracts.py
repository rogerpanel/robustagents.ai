"""M12 (seed): assume-guarantee contracts for additive budgets.

Each agent guarantees it stays under its own caps. If, for every counter, the
agents' caps sum to no more than the system cap, then the system stays under
its cap whatever the agents do to each other. This is the one composition rule
that needs no assumptions about interaction, which is why it is the seed; flows
and approvals across agents do not compose this way and are left to M12.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Mapping, Sequence

from .compile import SafeSet


class ContractError(ValueError):
    pass


@dataclass(frozen=True)
class Contract:
    agent: str
    caps: Mapping[str, float] = field(default_factory=dict)


def compose(system: SafeSet, contracts: Sequence[Contract]) -> dict[str, SafeSet]:
    """Check the contracts against the system safe set; return one safe set per agent.

    Every capped system counter must be capped in every contract: an agent with
    no bound on a counter guarantees nothing about it.
    """
    names = [c.agent for c in contracts]
    if len(set(names)) != len(names):
        raise ContractError("duplicate agent names")
    for counter, bound in system.caps.items():
        missing = [c.agent for c in contracts if counter not in c.caps]
        if missing:
            raise ContractError(f"{counter}: no guarantee from {missing}")
        total = sum(c.caps[counter] for c in contracts)
        if total > bound:
            raise ContractError(f"{counter}: guarantees sum to {total:g}, system cap is {bound:g}")
    return {c.agent: replace(system, name=f"{system.name}/{c.agent}", caps=dict(c.caps))
            for c in contracts}
