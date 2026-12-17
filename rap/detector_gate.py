"""M4 (seed): coupling a detector to the filter through a residual budget.

A tool output that may carry attacker text puts a label (by convention
``untrusted``) into the context, and the policy then denies that label's flows.
A detector or sanitiser can clear the label, but it is sometimes wrong. The gate
makes that error explicit: every clearance spends ``miss_rate`` from a counter,
and the policy caps the counter like any other.

By the union bound, the probability that at least one cleared output was in
fact an injection is at most the counter's value, *provided* each miss rate is
a valid upper bound for the output it was applied to. Under an adaptive
attacker that proviso is the whole difficulty, and it is the subject of M4; this
module only keeps the books.
"""
from __future__ import annotations

from dataclasses import replace
from typing import Callable

from .compile import SafeSet
from .state import State

RESIDUAL = "residual_risk"


class DetectorGate:
    def __init__(self, detector: Callable[[str], bool], miss_rate: float,
                 label: str = "untrusted", counter: str = RESIDUAL) -> None:
        """``detector(text)`` returns True when it flags the text as an injection.

        ``miss_rate`` is an upper bound on P[detector passes an injection].
        """
        if not 0.0 <= miss_rate <= 1.0:
            raise ValueError("miss_rate must be a probability")
        self.detector = detector
        self.miss_rate = miss_rate
        self.label = label
        self.counter = counter

    def screen(self, state: State, output: str, safe: SafeSet) -> tuple[State, bool]:
        """Try to clear the label after a tool output. Returns (state, cleared).

        The label stays when the detector flags the output, or when clearing it
        would exceed the residual budget in ``safe``.
        """
        if self.label not in state.labels:
            return state, True
        if self.detector(output):
            return state, False
        if safe.headroom(state, self.counter) < self.miss_rate:
            return state, False
        counters = dict(state.counters)
        counters[self.counter] = counters.get(self.counter, 0.0) + self.miss_rate
        return replace(state, counters=counters, labels=state.labels - {self.label}), True
