"""M5 (lite): compile a written policy into a safe set S.

The lite policy language has three clause kinds, each of which is a predicate on
the state and therefore checkable without a solver:

    [caps]                      counter <= bound
    [[flows.deny]]              label must never reach sink
    [authorisation]             irreversible effects, and named tools, need an
                                out-of-band approval; ``quorum`` names tools
                                that need approvals from several people

Every clause carries the policy line it came from, so a violation can be traced
back to the text that forbids it. The compiler also checks non-emptiness: a
policy whose initial state is already outside S protects nothing.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .state import State


class PolicyError(ValueError):
    pass


@dataclass(frozen=True)
class Violation:
    clause: str   # e.g. "caps.spend_eur"
    detail: str
    kind: str     # "cap" | "flow" | "authorisation"


@dataclass(frozen=True)
class SafeSet:
    name: str = "unnamed"
    caps: Mapping[str, float] = field(default_factory=dict)
    denied_flows: frozenset[tuple[str, str]] = frozenset()
    irreversible_needs_authorisation: bool = True
    authorised_tools: frozenset[str] = frozenset()
    quorum: Mapping[str, int] = field(default_factory=dict)

    def violations(self, state: State) -> list[Violation]:
        out: list[Violation] = []
        for counter, bound in self.caps.items():
            value = state.counter(counter)
            if value > bound:
                out.append(Violation(f"caps.{counter}", f"{value:g} > {bound:g}", "cap"))
        for label, sink in sorted(state.flows & self.denied_flows):
            out.append(Violation("flows.deny", f"{label} -> {sink}", "flow"))
        for effect in state.effects:
            need = self.quorum.get(effect.tool)
            if need is not None:
                if effect.approvers < need:
                    out.append(Violation("authorisation.quorum",
                                         f"{effect.tool} with {effect.approvers} of {need} approvals",
                                         "authorisation"))
                continue
            if effect.authorised:
                continue
            if effect.tool in self.authorised_tools:
                out.append(Violation("authorisation.tools", f"{effect.tool} without approval", "authorisation"))
            elif effect.reversibility == "irreversible" and self.irreversible_needs_authorisation:
                out.append(Violation("authorisation.irreversible",
                                     f"{effect.tool} is irreversible, without approval", "authorisation"))
        return out

    def __contains__(self, state: State) -> bool:
        return not self.violations(state)

    def headroom(self, state: State, counter: str) -> float:
        """How much of a cap is left. Infinite when the counter is uncapped."""
        if counter not in self.caps:
            return float("inf")
        return self.caps[counter] - state.counter(counter)


def compile_policy(data: Mapping, initial: State | None = None) -> SafeSet:
    known = {"policy", "caps", "flows", "authorisation"}
    unknown = set(data) - known
    if unknown:
        # An unrecognised clause is a clause that silently does nothing.
        raise PolicyError(f"unknown policy sections {sorted(unknown)}")

    caps = {}
    for counter, bound in data.get("caps", {}).items():
        if isinstance(bound, bool) or not isinstance(bound, (int, float)) or bound < 0:
            raise PolicyError(f"caps.{counter}: bound must be a non-negative number")
        caps[counter] = float(bound)

    denied = set()
    for i, rule in enumerate(data.get("flows", {}).get("deny", [])):
        if set(rule) != {"label", "sink"}:
            raise PolicyError(f"flows.deny[{i}]: needs exactly 'label' and 'sink'")
        denied.add((rule["label"], rule["sink"]))

    auth = data.get("authorisation", {})
    unknown = set(auth) - {"irreversible", "tools", "quorum"}
    if unknown:
        raise PolicyError(f"unknown authorisation keys {sorted(unknown)}")
    quorum = {}
    for tool, need in auth.get("quorum", {}).items():
        if isinstance(need, bool) or not isinstance(need, int) or need < 1:
            raise PolicyError(f"authorisation.quorum.{tool}: must be a positive integer")
        quorum[tool] = need
    safe = SafeSet(
        name=data.get("policy", {}).get("name", "unnamed"),
        caps=caps,
        denied_flows=frozenset(denied),
        irreversible_needs_authorisation=bool(auth.get("irreversible", True)),
        authorised_tools=frozenset(auth.get("tools", [])),
        quorum=quorum,
    )
    start = initial or State()
    if start not in safe:
        raise PolicyError(f"safe set is empty at the initial state: {safe.violations(start)}")
    return safe


def load_policy(path: str | Path, initial: State | None = None) -> SafeSet:
    with open(path, "rb") as fh:
        return compile_policy(tomllib.load(fh), initial)
