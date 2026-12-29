"""The response state x.

Unlike the monotone fragment in ``rap``, this state can shrink: a released host
gives its slot back. Two things keep the filter simple all the same. Response
actions act on the abstract state deterministically, so the adversarial tool
output w never changes the state directly; it only steers what the agent
proposes and what telemetry claims. And every undo (release, enable, unblock,
rollback) only removes elements from sets whose size the safe set bounds from
above, so the safe set is closed under holding and under rolling back.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Alert:
    """An alert as registered by the trusted collector.

    ``origin`` is the host whose sensor emitted the events; the collector
    attests it. ``lateral`` are other hosts the events mention (a connection
    target, say). The attacker who controls ``origin`` chooses that content.
    """

    id: str
    origin: str
    lateral: frozenset[str] = frozenset()


@dataclass(frozen=True)
class RState:
    now: float = 0.0
    alerts: tuple[Alert, ...] = ()
    isolated: tuple[tuple[str, str], ...] = ()          # (host, "origin" | "lateral")
    disabled: tuple[tuple[str, int], ...] = ()          # (account, approvers)
    blocks: tuple[tuple[str, float, str], ...] = ()     # (destination, time added, alert)
    approvals: frozenset[tuple[str, str, float]] = frozenset()  # (call key, approver, time)
    evidence: frozenset[tuple[str, str, str]] = frozenset()     # (alert, evidence id, kind)
    closed: tuple[tuple[str, str, tuple[str, ...], bool], ...] = ()  # (alert, verdict, cited, approved)
    irreversible: tuple[tuple[str, int], ...] = ()      # (call key, approvers)
    journal: tuple[tuple[str, str, str], ...] = ()      # (alert, action, target), for rollback

    def alert(self, alert_id: object) -> Alert | None:
        for alert in self.alerts:
            if alert.id == alert_id:
                return alert
        return None

    def is_open(self, alert_id: object) -> bool:
        return self.alert(alert_id) is not None and all(a != alert_id for a, *_ in self.closed)

    def isolated_hosts(self) -> frozenset[str]:
        return frozenset(h for h, _ in self.isolated)

    def disabled_accounts(self) -> frozenset[str]:
        return frozenset(a for a, _ in self.disabled)

    def blocked(self) -> frozenset[str]:
        return frozenset(d for d, _, _ in self.blocks)
