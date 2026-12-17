"""M1 (seed): effect abstractions.

An abstraction alpha maps a tool call to an over-approximation of what the call
can change, whatever the tool returns. The seed format is deliberately coarse:

* ``counters``  upper bound on each counter increment. A number is a constant
                bound; ``"arg:amount"`` reads a non-negative argument.
* ``reads``     labels the *output* may carry into the context (worst case: all).
* ``sinks``     places the call may write to. Every label already in the
                context is assumed to flow to every sink of the call.
* ``reversibility``  reversible | compensable | irreversible.
* ``requires``  permissions the call needs.
* ``clamp``     name of an argument the filter may reduce to fit a cap.

Soundness is an obligation on whoever writes the spec: the filter's guarantee
holds only if the real tool never exceeds its declared abstraction. A tool with
no spec has the abstraction "anything", and the filter does not admit it.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .state import Effect, State, ToolCall

REVERSIBILITY = ("reversible", "compensable", "irreversible")


class AbstractionError(ValueError):
    """The spec is malformed, or a call cannot be bounded by it."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    counters: Mapping[str, float | str] = field(default_factory=dict)
    reads: frozenset[str] = frozenset()
    sinks: frozenset[str] = frozenset()
    reversibility: str = "reversible"
    requires: frozenset[str] = frozenset()
    clamp: str | None = None

    def __post_init__(self) -> None:
        if self.reversibility not in REVERSIBILITY:
            raise AbstractionError(f"{self.name}: unknown reversibility {self.reversibility!r}")
        for counter, bound in self.counters.items():
            if isinstance(bound, str):
                if not bound.startswith("arg:"):
                    raise AbstractionError(f"{self.name}.{counter}: expected a number or 'arg:<name>'")
            elif bound < 0:
                raise AbstractionError(f"{self.name}.{counter}: increments must be non-negative")

    def increments(self, call: ToolCall) -> dict[str, float]:
        """Upper bound on each counter increment for this call."""
        out: dict[str, float] = {}
        for counter, bound in self.counters.items():
            if isinstance(bound, str):
                arg = bound[4:]
                value = call.args.get(arg)
                if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0 or value != value:
                    raise AbstractionError(
                        f"{self.name}: argument {arg!r} must be a non-negative number, got {value!r}")
                out[counter] = float(value)
            else:
                out[counter] = float(bound)
        return out

    def successor(self, state: State, call: ToolCall) -> State:
        """The worst-case successor: the join over every admissible tool output.

        Because every component is monotone, the join is itself a state, and it
        dominates each state the real call can produce.
        """
        counters = dict(state.counters)
        for counter, inc in self.increments(call).items():
            counters[counter] = counters.get(counter, 0.0) + inc
        authorised = self.name in state.authorisations
        return State(
            counters=counters,
            labels=state.labels | self.reads,
            permissions=state.permissions,
            authorisations=state.authorisations - {self.name},
            flows=state.flows | {(label, sink) for label in state.labels for sink in self.sinks},
            effects=state.effects + (Effect(self.name, self.reversibility, authorised),),
        )


class EffectModel:
    """A registry of tool abstractions."""

    def __init__(self, specs: Mapping[str, ToolSpec] | None = None) -> None:
        self._specs: dict[str, ToolSpec] = dict(specs or {})

    def add(self, spec: ToolSpec) -> None:
        self._specs[spec.name] = spec

    def get(self, tool: str) -> ToolSpec | None:
        return self._specs.get(tool)

    def __contains__(self, tool: str) -> bool:
        return tool in self._specs

    def __len__(self) -> int:
        return len(self._specs)

    def names(self) -> list[str]:
        return sorted(self._specs)

    @classmethod
    def from_dict(cls, data: Mapping) -> "EffectModel":
        model = cls()
        for name, raw in data.get("tools", {}).items():
            unknown = set(raw) - {"counters", "reads", "sinks", "reversibility", "requires", "clamp"}
            if unknown:
                raise AbstractionError(f"{name}: unknown keys {sorted(unknown)}")
            model.add(ToolSpec(
                name=name,
                counters=dict(raw.get("counters", {})),
                reads=frozenset(raw.get("reads", [])),
                sinks=frozenset(raw.get("sinks", [])),
                reversibility=raw.get("reversibility", "reversible"),
                requires=frozenset(raw.get("requires", [])),
                clamp=raw.get("clamp"),
            ))
        return model

    @classmethod
    def load(cls, path: str | Path) -> "EffectModel":
        with open(path, "rb") as fh:
            return cls.from_dict(tomllib.load(fh))
