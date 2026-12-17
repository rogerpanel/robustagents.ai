"""Shielding for agentic reinforcement learning.

The filter is a pre-shield in the sense of safe RL: the learner proposes, the
shield decides what reaches the environment. Two things matter for training and
both are exposed here:

* the learner must see that it was overridden, or it never learns to stop
  proposing unsafe calls; ``ShieldedStep.penalty`` is that signal;
* the guarantee must not depend on the learner, so the shield holds the state
  and the policy never touches it.

No RL framework is imported. ``ShieldedPolicy`` wraps any callable that maps an
observation to a ToolCall, so it sits in front of a gym-style ``env.step``.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Sequence

from .filter import Decision, Guard, Verdict
from .state import ToolCall


@dataclass(frozen=True)
class ShieldedStep:
    call: ToolCall | None   # pass this to the environment; None means no-op
    decision: Decision
    penalty: float          # add to the reward (it is <= 0)


class ShieldedPolicy:
    def __init__(self, policy: Callable[[Any], ToolCall], guard: Guard,
                 modify_penalty: float = -0.1, block_penalty: float = -1.0) -> None:
        self.policy = policy
        self.guard = guard
        self.modify_penalty = modify_penalty
        self.block_penalty = block_penalty
        self.overrides = 0
        self.steps = 0

    def act(self, observation: Any, reserve: Sequence[ToolCall] = ()) -> ShieldedStep:
        decision = self.guard.propose(self.policy(observation), reserve)
        self.steps += 1
        if decision.verdict is Verdict.ADMIT:
            penalty = 0.0
        else:
            self.overrides += 1
            penalty = self.modify_penalty if decision.verdict is Verdict.MODIFY else self.block_penalty
        return ShieldedStep(decision.call, decision, penalty)

    @property
    def override_rate(self) -> float:
        return self.overrides / self.steps if self.steps else 0.0
