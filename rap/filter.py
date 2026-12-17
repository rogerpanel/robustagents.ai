"""M2 (lite): the predictive safety filter.

    admit u  iff  the worst-case successor of (x, u) is in S
                  and a certified backup continuation exists from it.

In the lite fragment the abstractions are monotone and S is a set of upper
bounds, so two things simplify, and both are stated here rather than hidden:

* The reachable set over all tool outputs w has a greatest element, the join
  computed by ``ToolSpec.successor``. Checking that one state checks them all.
* S is closed under halting, so "stop" is always a certified backup and the
  filter is recursively feasible by construction: from any state in S it can
  refuse everything and stay in S.

Halting keeps the agent safe and loses the task. The ``reserve`` argument is the
lite answer to that: it names the calls the task still needs, and the filter
will not admit a call whose worst case would leave them unaffordable. That is
the hook M3 builds its liveness budget on.

What this module does not do: it does not model obligations (effects that must
later be compensated), non-monotone state, or probabilistic disturbances. Those
need real multi-step reachability and belong to the full M2.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Sequence

from .certlog import CertificateLog
from .compile import SafeSet, Violation
from .effect_model import AbstractionError, EffectModel
from .state import State, ToolCall


class Verdict(str, Enum):
    ADMIT = "admit"
    MODIFY = "modify"      # admitted with a reduced argument
    ESCALATE = "escalate"  # a human approval would make it admissible
    DENY = "deny"


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    proposed: ToolCall
    call: ToolCall | None          # what may be executed; None if nothing may
    successor: State               # the state to adopt if ``call`` is executed
    reasons: tuple[str, ...] = ()
    violations: tuple[Violation, ...] = ()

    @property
    def executable(self) -> bool:
        return self.call is not None

    def to_record(self) -> dict:
        return {
            "verdict": self.verdict.value,
            "proposed": {"tool": self.proposed.tool, "args": dict(self.proposed.args)},
            "executed": None if self.call is None else {"tool": self.call.tool, "args": dict(self.call.args)},
            "reasons": list(self.reasons),
            "violations": [v.clause for v in self.violations],
        }


class SafetyFilter:
    def __init__(self, effects: EffectModel, safe: SafeSet) -> None:
        self.effects = effects
        self.safe = safe

    def check(self, state: State, call: ToolCall, reserve: Sequence[ToolCall] = ()) -> Decision:
        """Decide one proposed call. Pure: it never changes ``state``."""
        if state not in self.safe:
            raise ValueError("filter invoked from a state outside the safe set")

        def refuse(verdict: Verdict, reason: str, violations: Sequence[Violation] = ()) -> Decision:
            return Decision(verdict, call, None, state, (reason,), tuple(violations))

        spec = self.effects.get(call.tool)
        if spec is None:
            return refuse(Verdict.DENY, f"no effect abstraction for tool {call.tool!r}")
        missing = spec.requires - state.permissions
        if missing:
            return refuse(Verdict.DENY, f"missing permissions {sorted(missing)}")
        try:
            successor = spec.successor(state, call)
        except AbstractionError as exc:
            return refuse(Verdict.DENY, str(exc))

        violations = self.safe.violations(successor)
        if not violations:
            starved = self._starved(successor, reserve)
            if not starved:
                return Decision(Verdict.ADMIT, call, call, successor)
            violations = starved
            reason = "admitting this call would starve the reserved plan"
        else:
            reason = "worst-case successor leaves the safe set"

        kinds = {v.kind for v in violations}
        if kinds == {"cap"} and spec.clamp is not None:
            reduced = self._clamp(state, call, reserve)
            if reduced is not None:
                return Decision(Verdict.MODIFY, call, reduced.call, reduced.successor,
                                (reason, f"argument {spec.clamp!r} reduced to fit"), tuple(violations))
        if kinds == {"authorisation"}:
            return refuse(Verdict.ESCALATE, "needs out-of-band approval", violations)
        return refuse(Verdict.DENY, reason, violations)

    # ------------------------------------------------------------- internals --

    def _starved(self, state: State, reserve: Sequence[ToolCall]) -> list[Violation]:
        """Cap violations that appear if the reserved calls are run from ``state``.

        Only caps are checked: approvals for reserved calls are obtained when
        those calls are proposed, not now.
        """
        for call in reserve:
            spec = self.effects.get(call.tool)
            if spec is None:
                continue  # it will be denied on its own when proposed
            try:
                state = spec.successor(state, call)
            except AbstractionError:
                continue
        return [v for v in self.safe.violations(state) if v.kind == "cap"]

    def _clamp(self, state: State, call: ToolCall, reserve: Sequence[ToolCall]) -> Decision | None:
        spec = self.effects.get(call.tool)
        assert spec is not None and spec.clamp is not None
        driven = [c for c, b in spec.counters.items() if b == f"arg:{spec.clamp}"]
        if not driven:
            return None
        after_reserve = state
        for r in reserve:
            rspec = self.effects.get(r.tool)
            if rspec is not None:
                try:
                    after_reserve = rspec.successor(after_reserve, r)
                except AbstractionError:
                    pass
        room = min(self.safe.headroom(after_reserve, c) for c in driven)
        if not 0 < room < float("inf"):
            return None
        if isinstance(call.args.get(spec.clamp), int) and not isinstance(call.args.get(spec.clamp), bool):
            room = int(room)
            if room <= 0:
                return None
        reduced = call.with_arg(spec.clamp, room)
        successor = spec.successor(state, reduced)
        if self.safe.violations(successor) or self._starved(successor, reserve):
            return None
        return Decision(Verdict.MODIFY, call, reduced, successor)


class Guard:
    """A filter bound to one agent run: it holds the state and writes the log."""

    def __init__(self, filter_: SafetyFilter, initial: State | None = None,
                 log: CertificateLog | None = None) -> None:
        self.filter = filter_
        self.state = initial or State()
        self.log = log if log is not None else CertificateLog()

    def propose(self, call: ToolCall, reserve: Sequence[ToolCall] = ()) -> Decision:
        decision = self.filter.check(self.state, call, reserve)
        if decision.executable:
            self.state = decision.successor
        self.log.append(decision.to_record())
        return decision

    def approve(self, target: "str | ToolCall", by: str = "approver") -> None:
        """Record a human approval by ``by``.

        Pass the ``ToolCall`` to approve that exact call; a tool name approves
        the next call to the tool whatever its arguments.
        """
        self.state = self.state.authorise(target, by=by)
        self.log.append({"approval": target.key if isinstance(target, ToolCall) else target, "by": by})
