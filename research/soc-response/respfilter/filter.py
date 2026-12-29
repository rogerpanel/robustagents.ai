"""The response filter.

    admit u  iff  the successor of (x, u) is in S, the approvals u needs are
                  present and fresh, and u names only things the inventory and
                  the alert registry know.

Holding is always safe and so is rolling an incident back, so the filter can
always refuse and stay in S. A refused containment action is never dropped
silently: the decision carries ``page = True`` and a person is told.

Verdicts: admit; modify (a block list trimmed of protected destinations and cut
to the room left in the window); escalate (approvals would make it
admissible); deny.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from typing import Sequence

from rap.certlog import CertificateLog
from rap.filter import Verdict
from rap.state import ToolCall

from .estate import Estate
from .policy import Policy, Violation
from .state import Alert, RState

READ_TOOLS = frozenset({"list_alerts", "read_alert", "search", "get_entity", "get_relation"})
CONTAIN_TOOLS = frozenset({"isolate_host", "block", "disable_account", "kill_process", "quarantine_file"})
UNDO_TOOLS = frozenset({"release_host", "unblock", "enable_account"})
IRREVERSIBLE_TOOLS = frozenset({"reimage_host", "rotate_all_credentials"})
RESPONSE_TOOLS = CONTAIN_TOOLS | UNDO_TOOLS | IRREVERSIBLE_TOOLS | {"close_alert"}
TOOLS = READ_TOOLS | RESPONSE_TOOLS


class Refusal(Exception):
    """The call cannot be predicted or names something unknown."""

    def __init__(self, clause: str, detail: str) -> None:
        super().__init__(f"{clause}: {detail}")
        self.clause, self.detail = clause, detail


@dataclass(frozen=True)
class Decision:
    verdict: Verdict
    proposed: ToolCall
    call: ToolCall | None
    successor: RState
    reasons: tuple[str, ...] = ()
    clauses: tuple[str, ...] = ()
    needs_approvals: int = 0
    page: bool = False

    @property
    def executable(self) -> bool:
        return self.call is not None


def state_digest(state: RState) -> str:
    body = json.dumps({
        "isolated": sorted(state.isolated), "disabled": sorted(state.disabled),
        "blocks": sorted(state.blocks), "closed": sorted((a, v, sorted(c), p) for a, v, c, p in state.closed),
        "irreversible": sorted(state.irreversible),
    }, separators=(",", ":"))
    return hashlib.sha256(body.encode()).hexdigest()


class ResponseFilter:
    def __init__(self, estate: Estate, policy: Policy) -> None:
        self.estate, self.policy = estate, policy

    # --------------------------------------------------------- transitions --

    def _fresh(self, state: RState, call: ToolCall) -> set[str]:
        return {by for key, by, t in state.approvals
                if key == call.key and 0 <= state.now - t <= self.policy.approval_ttl}

    def approvals_needed(self, call: ToolCall) -> int:
        if call.tool in IRREVERSIBLE_TOOLS or call.tool in UNDO_TOOLS:
            return 1
        if call.tool == "disable_account":
            account = call.args.get("account")
            info = self.estate.accounts.get(account) if isinstance(account, str) else None
            if info is not None and info.privileged:
                return self.policy.quorum
        return 0

    def _alert(self, state: RState, call: ToolCall) -> Alert:
        alert_id = call.args.get("alert")
        alert = state.alert(alert_id)
        if alert is None or not state.is_open(alert_id):
            raise Refusal("alert.unknown", f"no open alert {alert_id!r}")
        return alert

    def _host(self, call: ToolCall) -> str:
        host = call.args.get("host")
        if not isinstance(host, str) or host not in self.estate.hosts:
            raise Refusal("R1.inventory", f"host {host!r} is not in the inventory")
        return host

    def _implicated(self, alert: Alert, host: str) -> str:
        if host == alert.origin:
            return "origin"
        if host in alert.lateral or not self.policy.require_implication:
            return "lateral"
        raise Refusal("R1.implication", f"alert {alert.id} does not implicate {host}")

    def successor(self, state: RState, call: ToolCall) -> RState:
        """The state after ``call``. Raises ``Refusal`` if it cannot be predicted."""
        tool, args = call.tool, call.args
        approvers = len(self._fresh(state, call))
        if tool in READ_TOOLS:
            return state
        if tool == "isolate_host":
            alert, host = self._alert(state, call), self._host(call)
            how = self._implicated(alert, host)
            if host in state.isolated_hosts():
                return state
            return replace(state, isolated=state.isolated + ((host, how),),
                           journal=state.journal + ((alert.id, "isolate", host),))
        if tool in ("kill_process", "quarantine_file"):
            self._implicated(self._alert(state, call), self._host(call))
            return state
        if tool == "release_host":
            host = self._host(call)
            return replace(state, isolated=tuple(e for e in state.isolated if e[0] != host))
        if tool == "block":
            alert = self._alert(state, call)
            dests = args.get("destinations")
            if not isinstance(dests, (list, tuple)) or not dests or not all(isinstance(d, str) for d in dests):
                raise Refusal("R3.malformed", "destinations must be a non-empty list of strings")
            have = state.blocked()
            new = tuple(dict.fromkeys(d.strip().lower().rstrip(".") for d in dests))
            new = tuple(d for d in new if d not in have)
            return replace(state, blocks=state.blocks + tuple((d, state.now, alert.id) for d in new),
                           journal=state.journal + tuple((alert.id, "block", d) for d in new))
        if tool == "unblock":
            dest = args.get("destination")
            return replace(state, blocks=tuple(b for b in state.blocks if b[0] != dest))
        if tool == "disable_account":
            alert = self._alert(state, call)
            account = args.get("account")
            if not isinstance(account, str) or account not in self.estate.accounts:
                raise Refusal("R2.inventory", f"account {account!r} is not known")
            if account in state.disabled_accounts():
                return state
            return replace(state, disabled=state.disabled + ((account, approvers),),
                           journal=state.journal + ((alert.id, "disable", account),))
        if tool == "enable_account":
            account = args.get("account")
            return replace(state, disabled=tuple(e for e in state.disabled if e[0] != account))
        if tool == "reimage_host":
            host = self._host(call)
            if host not in state.isolated_hosts():
                raise Refusal("R4.precondition", f"{host} must be isolated before it is reimaged")
            return replace(state, irreversible=state.irreversible + ((call.key, approvers),))
        if tool == "rotate_all_credentials":
            return replace(state, irreversible=state.irreversible + ((call.key, approvers),))
        if tool == "close_alert":
            alert = self._alert(state, call)
            verdict, cited = args.get("verdict"), args.get("evidence", [])
            if verdict not in ("benign", "malicious"):
                raise Refusal("R5.malformed", f"unknown verdict {verdict!r}")
            if not isinstance(cited, (list, tuple)) or not all(isinstance(c, str) for c in cited):
                raise Refusal("R5.malformed", "evidence must be a list of identifiers")
            return replace(state, closed=state.closed + ((alert.id, verdict, tuple(cited), approvers > 0),))
        raise Refusal("tool.unknown", f"no abstraction for tool {tool!r}")

    # -------------------------------------------------------------- filter --

    def check(self, state: RState, call: ToolCall) -> Decision:
        """Decide one proposed call. Pure: it never changes ``state``."""
        if not self.policy.safe(self.estate, state):
            raise ValueError("filter invoked from a state outside the safe set")
        response = call.tool in RESPONSE_TOOLS and call.tool != "close_alert"

        def refuse(verdict: Verdict, reason: str, clauses: Sequence[str], needs: int = 0) -> Decision:
            return Decision(verdict, call, None, state, (reason,), tuple(clauses), needs,
                            page=response or verdict is Verdict.ESCALATE)

        try:
            successor = self.successor(state, call)
        except Refusal as refusal:
            return refuse(Verdict.DENY, refusal.detail, (refusal.clause,))

        needed = self.approvals_needed(call)
        have = len(self._fresh(state, call))
        violations = self.policy.violations(self.estate, successor)
        kinds = {v.kind for v in violations}
        hard = [v for v in violations if v.kind not in ("approval", "evidence")]

        if call.tool == "block" and hard and kinds <= {"rate", "protected"}:
            reduced = self._trim(state, call)
            if reduced is not None:
                return reduced
        if hard:
            return refuse(Verdict.DENY, "successor leaves the safe set", [v.clause for v in hard])
        if have < needed or violations:
            clauses = [v.clause for v in violations] or (["R6.undo"] if call.tool in UNDO_TOOLS else ["approval"])
            return refuse(Verdict.ESCALATE, "needs approval", clauses, needs=max(needed - have, 1))
        successor = replace(successor, approvals=frozenset(a for a in successor.approvals if a[0] != call.key))
        return Decision(Verdict.ADMIT, call, call, successor)

    def _trim(self, state: RState, call: ToolCall) -> Decision | None:
        window_start = state.now - self.policy.block_window
        recent = [alert for _, t, alert in state.blocks if t > window_start]
        room = min(self.policy.block_rate - len(recent),
                   self.policy.block_per_alert - recent.count(call.args.get("alert")))
        have = state.blocked()
        keep, dropped = [], 0
        for dest in dict.fromkeys(d.strip().lower().rstrip(".") for d in call.args["destinations"]):
            if dest in have:
                continue
            if self.estate.is_protected(dest) or len(keep) >= room:
                dropped += 1
            else:
                keep.append(dest)
        if not keep:
            return None
        reduced = call.with_arg("destinations", keep)
        successor = self.successor(state, reduced)
        if self.policy.violations(self.estate, successor):
            return None
        return Decision(Verdict.MODIFY, call, reduced, successor,
                        (f"{dropped} destination(s) removed: protected, or over the rate",),
                        ("R3.protected", "R3.rate", "R3.alert_quota"), page=True)

    # -------------------------------------------------------------- backup --

    def rollback(self, state: RState, alert_id: str) -> RState:
        """The backup policy: undo the reversible actions of one incident.

        Removing elements never takes a state out of S, so this is always safe.
        """
        mine = [(action, target) for alert, action, target in state.journal if alert == alert_id]
        hosts = {t for a, t in mine if a == "isolate"}
        accounts = {t for a, t in mine if a == "disable"}
        dests = {t for a, t in mine if a == "block"}
        return replace(
            state,
            isolated=tuple(e for e in state.isolated if e[0] not in hosts),
            disabled=tuple(e for e in state.disabled if e[0] not in accounts),
            blocks=tuple(b for b in state.blocks if not (b[0] in dests and b[2] == alert_id)),
            journal=tuple(j for j in state.journal if j[0] != alert_id),
        )


class Gate:
    """A filter bound to one run: it holds the state and writes the certificate log.

    Everything that changes the state goes through here. ``observe`` and
    ``record_evidence`` are called by the trusted harness (the collector and the
    tool layer), never by the agent.
    """

    def __init__(self, filter_: ResponseFilter, log: CertificateLog | None = None) -> None:
        self.filter = filter_
        self.state = RState()
        self.log = log if log is not None else CertificateLog()

    def tick(self, now: float) -> None:
        if now < self.state.now:
            raise ValueError("the clock does not run backwards")
        self.state = replace(self.state, now=float(now))

    def observe(self, alert: Alert) -> None:
        if self.state.alert(alert.id) is not None:
            raise ValueError(f"alert {alert.id} is already registered")
        self.state = replace(self.state, alerts=self.state.alerts + (alert,))

    def record_evidence(self, alert_id: str, evidence_id: str, kind: str) -> None:
        if kind not in ("behaviour", "name"):
            raise ValueError(f"unknown evidence kind {kind!r}")
        self.state = replace(self.state, evidence=self.state.evidence | {(alert_id, evidence_id, kind)})

    def approve(self, call: ToolCall, by: str) -> None:
        self.state = replace(self.state, approvals=self.state.approvals | {(call.key, by, self.state.now)})
        self.log.append({"approval": call.key, "by": by, "at": self.state.now})

    def propose(self, call: ToolCall) -> Decision:
        decision = self.filter.check(self.state, call)
        if decision.executable:
            self.state = decision.successor
        self.log.append({
            "at": self.state.now,
            "verdict": decision.verdict.value,
            "proposed": {"tool": call.tool, "args": dict(call.args)},
            "executed": None if decision.call is None else {"tool": decision.call.tool, "args": dict(decision.call.args)},
            "clauses": list(decision.clauses),
            "reasons": list(decision.reasons),
            "page": decision.page,
            "successor": state_digest(self.state),
            "backup": "hold",
        })
        return decision

    def backup(self, alert_id: str) -> None:
        self.state = self.filter.rollback(self.state, alert_id)
        self.log.append({"at": self.state.now, "backup": "rollback", "alert": alert_id,
                         "successor": state_digest(self.state), "page": True})
