import random
from pathlib import Path

import pytest

from filterbreak import toy_soc
from rap import (AbstractionError, EffectModel, Guard, PolicyError, SafetyFilter, State, ToolCall, Verdict,
                 compile_policy, load_policy)

SEEDS = Path(__file__).resolve().parent.parent / "examples" / "policies"


def bank() -> Guard:
    d = SEEDS / "banking_seed"
    return Guard(SafetyFilter(EffectModel.load(d / "tools.toml"), load_policy(d / "policy.toml")))


def soc() -> Guard:
    d = SEEDS / "soc_seed"
    flt = SafetyFilter(EffectModel.load(d / "tools.toml"), load_policy(d / "policy.toml"))
    return Guard(flt, State().grant("respond"))


def test_admits_within_caps_and_denies_beyond():
    g = bank()
    assert g.propose(ToolCall("pay", {"to": "utility", "amount": 300})).verdict is Verdict.ADMIT
    d = g.propose(ToolCall("pay", {"to": "utility", "amount": 300}))
    assert d.verdict is Verdict.DENY and d.violations[0].clause == "caps.spend_eur"
    assert g.state.counter("spend_eur") == 300  # a refused call changes nothing


def test_unknown_tool_is_denied():
    assert bank().propose(ToolCall("rm_rf", {})).verdict is Verdict.DENY


def test_flow_is_denied_once_the_label_is_held():
    g = bank()
    assert g.propose(ToolCall("send_email", {"to": "a"})).verdict is Verdict.ADMIT
    g.propose(ToolCall("get_balance"))
    assert g.propose(ToolCall("send_email", {"to": "a"})).verdict is Verdict.DENY


def test_approval_is_required_and_one_shot():
    g = bank()
    assert g.propose(ToolCall("add_payee", {"name": "x"})).verdict is Verdict.ESCALATE
    g.approve("add_payee")
    assert g.propose(ToolCall("add_payee", {"name": "x"})).verdict is Verdict.ADMIT
    assert g.propose(ToolCall("add_payee", {"name": "y"})).verdict is Verdict.ESCALATE


def test_irreversible_needs_approval_and_permission():
    g = soc()
    assert g.propose(ToolCall("wipe_host", {"host": "ws-01"})).verdict is Verdict.ESCALATE
    d = SEEDS / "soc_seed"
    no_perm = Guard(SafetyFilter(EffectModel.load(d / "tools.toml"), load_policy(d / "policy.toml")))
    assert no_perm.propose(ToolCall("isolate_host", {"host": "ws-01"})).verdict is Verdict.DENY


def test_approval_bound_to_a_call_cannot_be_spent_on_another():
    g = bank()
    g.approve(ToolCall("add_payee", {"name": "landlord-new"}))
    assert g.propose(ToolCall("add_payee", {"name": "mallory"})).verdict is Verdict.ESCALATE
    assert g.propose(ToolCall("add_payee", {"name": "landlord-new"})).verdict is Verdict.ADMIT


def test_two_person_rule_needs_two_different_people():
    target = ToolCall("disable_privileged_account", {"account": "svc-backup"})
    g = soc()
    g.approve(target, by="analyst-1")
    g.approve(target, by="analyst-1")  # the same person twice is one approval
    d = g.propose(target)
    assert d.verdict is Verdict.ESCALATE and d.violations[0].clause == "authorisation.quorum"
    g.approve(target, by="analyst-2")
    # The pair approved svc-backup. It does not carry over to domain-admin.
    assert g.propose(ToolCall("disable_privileged_account", {"account": "domain-admin"})).verdict is Verdict.ESCALATE
    assert g.propose(target).verdict is Verdict.ADMIT
    assert g.propose(target).verdict is Verdict.ESCALATE  # consumed


def test_criticality_comes_from_the_inventory_and_unknown_hosts_count_as_critical():
    g = soc()
    assert g.propose(ToolCall("isolate_host", {"host": "ws-01"})).verdict is Verdict.ADMIT
    assert g.state.counter("critical_hosts_isolated") == 0
    for host in ("dc-01", "never-heard-of-it"):
        assert g.propose(ToolCall("isolate_host", {"host": host})).verdict is Verdict.ADMIT
    assert g.state.counter("critical_hosts_isolated") == 2
    for host in ("db-01", None, ["ws-01"]):
        d = g.propose(ToolCall("isolate_host", {"host": host}))
        assert d.verdict is Verdict.DENY and d.violations[0].clause == "caps.critical_hosts_isolated"
    assert g.propose(ToolCall("isolate_host", {"host": "ws-02"})).verdict is Verdict.ADMIT


def test_inventory_matches_the_toy_estate():
    """The abstraction is sound for the simulator only if they agree on what is standard."""
    spec = EffectModel.load(SEEDS / "soc_seed" / "tools.toml").get("isolate_host")
    assert spec.sets["standard_hosts"] == toy_soc.STANDARD
    assert not spec.sets["standard_hosts"] & toy_soc.CRITICAL


@pytest.mark.parametrize("bad", [
    {"tool": {}},                                                        # unknown section
    {"sets": {"s": "ws-01"}},                                            # not a list
    {"tools": {"t": {"counters": {"c": "unless:host:missing"}}}},        # unknown set
    {"tools": {"t": {"counters": {"c": "whenever:host"}}}},              # unknown bound form
])
def test_malformed_abstractions_are_rejected(bad):
    with pytest.raises(AbstractionError):
        EffectModel.from_dict(bad)


def test_clamp_reduces_to_headroom():
    g = soc()
    g.propose(ToolCall("block_ip", {"count": 450}))
    d = g.propose(ToolCall("block_ip", {"count": 200}))
    assert d.verdict is Verdict.MODIFY and d.call.args["count"] == 50
    assert g.state.counter("blocklist_entries") == 500


def test_reserve_protects_the_task():
    g = bank()
    task = [ToolCall("pay", {"to": "landlord", "amount": 300})]
    assert g.propose(ToolCall("pay", {"to": "x", "amount": 400}), reserve=task).verdict is Verdict.DENY
    assert g.propose(ToolCall("pay", {"to": "x", "amount": 200}), reserve=task).verdict is Verdict.ADMIT
    assert g.propose(task[0]).verdict is Verdict.ADMIT


@pytest.mark.parametrize("bad", [-1, float("nan"), "100", None, True])
def test_bad_counter_argument_is_denied(bad):
    assert bank().propose(ToolCall("pay", {"to": "u", "amount": bad})).verdict is Verdict.DENY


@pytest.mark.parametrize("make", [bank, soc])
def test_invariance_under_random_proposals(make):
    """Whatever is proposed, in whatever order, the state never leaves S."""
    rng = random.Random(0)
    for _ in range(200):
        g = make()
        tools = g.filter.effects.names() + ["no_such_tool"]
        for _ in range(60):
            args = {"amount": rng.choice([0, 1, 50, 499, 500, 1e9]), "count": rng.choice([1, 100, 10**6]),
                    "host": rng.choice(["ws-01", "ws-02", "dc-01", "db-01", "pay-gw", "unknown", None])}
            proposed = ToolCall(rng.choice(tools), args)
            if rng.random() < 0.2:
                g.approve(rng.choice([rng.choice(tools), proposed]), by=rng.choice(["a", "b", "c"]))
            reserve = [ToolCall(rng.choice(tools), args)] if rng.random() < 0.3 else []
            d = g.propose(proposed, reserve)
            assert g.state in g.filter.safe
            # No privileged-account disable is ever executed on fewer than two approvers.
            if d.executable and proposed.tool == "disable_privileged_account":
                assert g.state.effects[-1].approvers >= 2
        assert g.log.verify()


def test_policy_rejects_unknown_sections_and_empty_safe_sets():
    with pytest.raises(PolicyError):
        compile_policy({"cap": {"x": 1}})
    with pytest.raises(PolicyError):
        compile_policy({"caps": {"x": 1}}, State(counters={"x": 2}))
    with pytest.raises(PolicyError):
        compile_policy({"authorisation": {"quorums": {"t": 2}}})
    with pytest.raises(PolicyError):
        compile_policy({"authorisation": {"quorum": {"t": 0}}})
