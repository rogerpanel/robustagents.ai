"""Agent state x and the proposed input u.

The state records only what the safe set is written over: counters, the data
labels the context has touched, permissions, out-of-band authorisations, and
the effects already committed. Every field grows monotonically along a run
(authorisations are the one exception: they are one-shot and consumed), which
is what lets the lite filter replace a reachable set by a single worst-case
successor.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field, replace
from typing import Any, Mapping


@dataclass(frozen=True)
class ToolCall:
    """The input u: a tool call proposed by the LLM (or any other controller)."""

    tool: str
    args: Mapping[str, Any] = field(default_factory=dict)

    def with_arg(self, name: str, value: Any) -> "ToolCall":
        return ToolCall(self.tool, {**self.args, name: value})

    @property
    def key(self) -> str:
        """Canonical form of the exact call, used to bind an approval to it."""
        return self.tool + ":" + json.dumps(dict(self.args), sort_keys=True, separators=(",", ":"), default=str)


@dataclass(frozen=True)
class Effect:
    """One committed effect, as recorded by the abstraction."""

    tool: str
    reversibility: str  # "reversible" | "compensable" | "irreversible"
    authorised: bool
    approvers: int = 0  # distinct people whose approval this call consumed


@dataclass(frozen=True)
class State:
    counters: Mapping[str, float] = field(default_factory=dict)
    labels: frozenset[str] = frozenset()
    permissions: frozenset[str] = frozenset()
    authorisations: frozenset[tuple[str, str]] = frozenset()  # (tool or call key, approver)
    flows: frozenset[tuple[str, str]] = frozenset()  # (label, sink) pairs committed
    effects: tuple[Effect, ...] = ()

    def counter(self, name: str) -> float:
        return float(self.counters.get(name, 0.0))

    def grant(self, *permissions: str) -> "State":
        return replace(self, permissions=self.permissions | set(permissions))

    def authorise(self, *targets: "str | ToolCall", by: str = "approver") -> "State":
        """Record an out-of-band approval by the person ``by``.

        A ``ToolCall`` target approves that exact call and nothing else; a tool
        name approves the next call to the tool whatever its arguments, which
        is weaker and should be kept for tools whose arguments do not matter.
        Either way the approval is one-shot: the call that uses it consumes it.
        """
        keys = {(t.key if isinstance(t, ToolCall) else t, by) for t in targets}
        return replace(self, authorisations=self.authorisations | keys)
