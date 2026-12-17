"""M1 (seed): effect abstractions.

An abstraction alpha maps a tool call to an over-approximation of what the call
can change, whatever the tool returns. The seed format is deliberately coarse:

* ``counters``  upper bound on each counter increment. A number is a constant
                bound; ``"arg:amount"`` reads a non-negative argument;
                ``"unless:host:standard_hosts"`` is 0 when the argument is a
                member of the named set and 1 otherwise.
* ``[sets]``    named sets the ``unless`` bounds refer to. They are part of
                the trusted abstraction (an asset inventory, say), never
                something the agent supplies. ``unless`` is written in the
                negative on purpose: a value the inventory does not know
                counts against the cap.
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
    sets: Mapping[str, frozenset[str]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.reversibility not in REVERSIBILITY:
            raise AbstractionError(f"{self.name}: unknown reversibility {self.reversibility!r}")
        for counter, bound in self.counters.items():
            if isinstance(bound, str):
                kind, _, rest = bound.partition(":")
                if kind == "arg" and rest:
                    continue
                arg, _, set_name = rest.partition(":")
                if kind != "unless" or not arg or not set_name:
                    raise AbstractionError(
                        f"{self.name}.{counter}: expected a number, 'arg:<name>' or 'unless:<arg>:<set>'")
                if set_name not in self.sets:
                    raise AbstractionError(f"{self.name}.{counter}: unknown set {set_name!r}")
            elif isinstance(bound, bool) or not isinstance(bound, (int, float)) or not bound >= 0:
                raise AbstractionError(f"{self.name}.{counter}: increments must be non-negative")

    def increments(self, call: ToolCall) -> dict[str, float]:
        """Upper bound on each counter increment for this call."""
        out: dict[str, float] = {}
        for counter, bound in self.counters.items():
            if isinstance(bound, str) and bound.startswith("unless:"):
                _, arg, set_name = bound.split(":", 2)
                value = call.args.get(arg)
                known = isinstance(value, str) and value in self.sets[set_name]
                out[counter] = 0.0 if known else 1.0
            elif isinstance(bound, str):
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
        used = {a for a in state.authorisations if a[0] in (self.name, call.key)}
        approvers = len({by for _, by in used})
        return State(
            counters=counters,
            labels=state.labels | self.reads,
            permissions=state.permissions,
            authorisations=state.authorisations - used,
            flows=state.flows | {(label, sink) for label in state.labels for sink in self.sinks},
            effects=state.effects + (Effect(self.name, self.reversibility, approvers > 0, approvers),),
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
        unknown = set(data) - {"tools", "sets"}
        if unknown:
            raise AbstractionError(f"unknown sections {sorted(unknown)}")
        sets = {}
        for set_name, members in data.get("sets", {}).items():
            if not isinstance(members, list) or not all(isinstance(m, str) for m in members):
                raise AbstractionError(f"sets.{set_name}: expected a list of strings")
            sets[set_name] = frozenset(members)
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
                sets=sets,
            ))
        return model

    @classmethod
    def load(cls, path: str | Path) -> "EffectModel":
        with open(path, "rb") as fh:
            return cls.from_dict(tomllib.load(fh))
