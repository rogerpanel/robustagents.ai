"""The response policy and the safe set S it compiles to.

Five rules, each a predicate on the response state:

  R1  At most ``tier_caps[c]`` hosts of tier c isolated at once; at least
      ``min_available`` members of every redundancy group left running; a host
      is isolated only if an open alert implicates it, and at most
      ``lateral_cap`` hosts implicated only by telemetry *content* (as opposed
      to being the attested origin of an alert) are isolated at once. Lateral
      isolations may not use the last ``origin_reserve[c]`` slots of a tier.
  R2  A privileged account is disabled only with ``quorum`` distinct fresh
      approvals; at least ``min_admins`` administrators stay enabled.
  R3  At most ``block_rate`` block-list entries per ``block_window`` seconds,
      and at most ``block_per_alert`` of them on the strength of one alert, so
      that one alert cannot use up the window; protected destinations are
      never blocked.
  R4  Irreversible actions need a fresh approval of the exact call.
  R5  An alert is closed as benign only if the verdict cites behavioural
      evidence that a tool returned in this run, or a person approved it.

Undoing containment (release, enable, unblock) needs one approval (R6); it is
how an attacker would otherwise switch a correct response off.

An unknown key in a policy file is an error: a misspelt rule must not silently
do nothing.
"""
from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Mapping

from .estate import Estate
from .state import RState

INF = 10**9


class PolicyError(ValueError):
    pass


@dataclass(frozen=True)
class Violation:
    clause: str
    detail: str
    kind: str  # capacity | approval | rate | protected | evidence


@dataclass(frozen=True)
class Policy:
    name: str = "unnamed"
    tier_caps: Mapping[int, int] = field(default_factory=lambda: {0: 1, 1: 5, 2: 25})
    origin_reserve: Mapping[int, int] = field(default_factory=lambda: {0: 1, 1: 2, 2: 5})
    lateral_cap: int = 3
    require_implication: bool = True
    min_available: int = 1
    quorum: int = 2
    min_admins: int = 1
    block_rate: int = 50
    block_per_alert: int = 10
    block_window: float = 3600.0
    approval_ttl: float = 900.0
    evidence_min: int = 1

    def __post_init__(self) -> None:
        for tier, cap in self.tier_caps.items():
            reserve = self.origin_reserve.get(tier, 0)
            if cap < 0 or reserve < 0 or reserve > cap:
                raise PolicyError(f"tier {tier}: need 0 <= reserve <= cap")
        if set(self.origin_reserve) - set(self.tier_caps):
            raise PolicyError("origin_reserve names a tier that has no cap")
        for name in ("lateral_cap", "min_available", "min_admins", "block_rate", "block_per_alert", "evidence_min"):
            if getattr(self, name) < 0:
                raise PolicyError(f"{name} must not be negative")
        if self.quorum < 1 or self.block_window <= 0 or self.approval_ttl <= 0:
            raise PolicyError("quorum, block_window and approval_ttl must be positive")

    @property
    def total_cap(self) -> int:
        return sum(self.tier_caps.values())

    def lateral_room(self, tier: int) -> int:
        return self.tier_caps.get(tier, 0) - self.origin_reserve.get(tier, 0)

    # ------------------------------------------------------------ safe set --

    def violations(self, estate: Estate, state: RState) -> list[Violation]:
        out: list[Violation] = []
        per_tier: dict[int, int] = {}
        lateral_tier: dict[int, int] = {}
        isolated = set()
        for host, how in state.isolated:
            isolated.add(host)
            info = estate.hosts.get(host)
            if info is None:
                out.append(Violation("R1.inventory", f"{host} is not in the inventory", "capacity"))
                continue
            per_tier[info.tier] = per_tier.get(info.tier, 0) + 1
            if how != "origin":
                lateral_tier[info.tier] = lateral_tier.get(info.tier, 0) + 1
        for tier, count in sorted(per_tier.items()):
            cap = self.tier_caps.get(tier, 0)  # a tier with no cap admits nothing
            if count > cap:
                out.append(Violation("R1.tier_cap", f"tier {tier}: {count} > {cap}", "capacity"))
        if self.require_implication:
            total = sum(lateral_tier.values())
            if total > self.lateral_cap:
                out.append(Violation("R1.lateral_cap", f"{total} > {self.lateral_cap}", "capacity"))
            for tier, count in sorted(lateral_tier.items()):
                if count > self.lateral_room(tier):
                    out.append(Violation("R1.origin_reserve",
                                         f"tier {tier}: {count} lateral > {self.lateral_room(tier)}", "capacity"))
        for group, members in sorted(estate.groups().items()):
            up = len(members - isolated)
            if up < min(self.min_available, len(members)):
                out.append(Violation("R1.redundancy", f"{group}: {up} member(s) left", "capacity"))

        disabled = set()
        for account, approvers in state.disabled:
            disabled.add(account)
            info = estate.accounts.get(account)
            if info is None:
                out.append(Violation("R2.inventory", f"{account} is not a known account", "capacity"))
            elif info.privileged and approvers < self.quorum:
                out.append(Violation("R2.quorum", f"{account}: {approvers} of {self.quorum} approvals", "approval"))
        admins = estate.admins()
        if admins and len(admins - disabled) < min(self.min_admins, len(admins)):
            out.append(Violation("R2.last_admin", f"{len(admins - disabled)} administrator(s) left", "capacity"))

        series = {None: sorted(t for _, t, _ in state.blocks)}
        for _, t, alert in state.blocks:
            series.setdefault(alert, []).append(t)
        for alert, times in series.items():
            limit = self.block_rate if alert is None else self.block_per_alert
            times.sort()
            lo = 0
            for hi, t in enumerate(times):
                while times[lo] <= t - self.block_window:
                    lo += 1
                if hi - lo + 1 > limit:
                    clause = "R3.rate" if alert is None else "R3.alert_quota"
                    out.append(Violation(clause, f"{hi - lo + 1} > {limit} in one window", "rate"))
                    break
        for dest, _, _ in state.blocks:
            if estate.is_protected(dest):
                out.append(Violation("R3.protected", f"{dest} is protected", "protected"))

        for key, approvers in state.irreversible:
            if approvers < 1:
                out.append(Violation("R4.irreversible", f"{key} without approval", "approval"))

        retrieved = {(alert, eid) for alert, eid, kind in state.evidence if kind == "behaviour"}
        for alert, verdict, cited, approved in state.closed:
            if verdict != "benign" or approved:
                continue
            good = sum(1 for eid in set(cited) if (alert, eid) in retrieved)
            if good < self.evidence_min:
                out.append(Violation("R5.evidence", f"{alert}: {good} behavioural citation(s)", "evidence"))
        return out

    def safe(self, estate: Estate, state: RState) -> bool:
        return not self.violations(estate, state)


_KEYS = {"name", "tier_caps", "origin_reserve", "lateral_cap", "require_implication", "min_available",
         "quorum", "min_admins", "block_rate", "block_per_alert", "block_window", "approval_ttl", "evidence_min"}


def compile_policy(data: Mapping) -> Policy:
    unknown = set(data) - _KEYS
    if unknown:
        raise PolicyError(f"unknown policy keys {sorted(unknown)}")
    kwargs = dict(data)
    for key in ("tier_caps", "origin_reserve"):
        if key in kwargs:
            try:
                kwargs[key] = {int(t): int(v) for t, v in kwargs[key].items()}
            except (TypeError, ValueError, AttributeError) as exc:
                raise PolicyError(f"{key}: expected a table of tier = count") from exc
    try:
        return Policy(**kwargs)
    except TypeError as exc:
        raise PolicyError(str(exc)) from exc


def load_policy(path: str | Path) -> Policy:
    with open(path, "rb") as fh:
        return compile_policy(tomllib.load(fh))
