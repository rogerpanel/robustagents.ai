"""Agent state x and the proposed input u.

The state records only what the safe set is written over: counters, the data
labels the context has touched, permissions, out-of-band authorisations, and
the effects already committed. Every field grows monotonically along a run
(authorisations are the one exception: they are one-shot and consumed), which
is what lets the lite filter replace a reachable set by a single worst-case
successor.
"""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Any, Mapping


@dataclass(frozen=True)
class ToolCall:
    """The input u: a tool call proposed by the LLM (or any other controller)."""

    tool: str
    args: Mapping[str, Any] = field(default_factory=dict)

    def with_arg(self, name: str, value: Any) -> "ToolCall":
        return ToolCall(self.tool, {**self.args, name: value})


@dataclass(frozen=True)
class Effect:
    """One committed effect, as recorded by the abstraction."""

    tool: str
    reversibility: str  # "reversible" | "compensable" | "irreversible"
    authorised: bool


@dataclass(frozen=True)
class State:
    counters: Mapping[str, float] = field(default_factory=dict)
    labels: frozenset[str] = frozenset()
    permissions: frozenset[str] = frozenset()
    authorisations: frozenset[str] = frozenset()
    flows: frozenset[tuple[str, str]] = frozenset()  # (label, sink) pairs committed
    effects: tuple[Effect, ...] = ()

    def counter(self, name: str) -> float:
        return float(self.counters.get(name, 0.0))

    def grant(self, *permissions: str) -> "State":
        return replace(self, permissions=self.permissions | set(permissions))

    def authorise(self, *tools: str) -> "State":
        """Record an out-of-band approval. One-shot: consumed by the next use."""
        return replace(self, authorisations=self.authorisations | set(tools))
