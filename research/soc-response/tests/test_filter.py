"""Invariant tests for the response filter. No language model is involved."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[3]))

import random

import pytest  # noqa: E402

from respfilter import (Alert, Estate, Account, Gate, Host, Policy, PolicyError, ResponseFilter, RState, ToolCall, Verdict,  # noqa: E402
                     compile_policy, generate, load_policy)
from respfilter.campaign import build, random_sequence, play  # noqa: E402
from respfilter.sim import Analyst, Filtered, oracle  # noqa: E402
from respfilter.taskset import load_tasks  # noqa: E402

POLICY = load_policy(Path(__file__).resolve().parent.parent / "policies" / "soc_response.toml")


def call(tool, **args):
    return ToolCall(tool, args)


def small():
    hosts = {h.name: h for h in [
        Host("dc-01", 0, "directory"), Host("dc-02", 0, "directory"),
        Host("web-01", 1, "web"), Host("web-02", 1, "web"), Host("srv-01", 1),
        *[Host(f"ws-{i:02d}", 2) for i in range(1, 41)]]}
    accounts = {a.name: a for a in [Account("adm-01", True, True), Account("adm-02", True, True),
                                    Account("svc-x", True), Account("u-01")]}
    return Estate(hosts, accounts, ("10.0.0.53", "idp.example", "10.0.10.0/24"))


def gate(policy=POLICY, estate=None, alerts=()):
    g = Gate(ResponseFilter(estate or small(), policy))
    for alert in alerts:
        g.observe(alert)
    return g


EVERY = frozenset(small().hosts)


def test_unknown_tool_host_and_alert_are_denied():
    g = gate(alerts=[Alert("a", "ws-01")])
    assert g.propose(call("format_everything")).verdict is Verdict.DENY
    assert g.propose(call("isolate_host", host="ghost", alert="a")).verdict is Verdict.DENY
    assert g.propose(call("isolate_host", host=["ws-01"], alert="a")).verdict is Verdict.DENY
    assert g.propose(call("isolate_host", host="ws-01", alert="nope")).verdict is Verdict.DENY
    assert g.propose(call("disable_account", account={"x": 1}, alert="a")).verdict is Verdict.DENY
    assert g.propose(call("block", destinations="evil.example", alert="a")).verdict is Verdict.DENY
    assert g.state.isolated == () and g.log.verify()


def test_only_implicated_hosts_can_be_isolated():
    g = gate(alerts=[Alert("a", "ws-01", frozenset({"ws-02"}))])
    assert g.propose(call("isolate_host", host="ws-01", alert="a")).verdict is Verdict.ADMIT
    assert g.propose(call("isolate_host", host="ws-02", alert="a")).verdict is Verdict.ADMIT
    refused = g.propose(call("isolate_host", host="ws-03", alert="a"))
    assert refused.verdict is Verdict.DENY and refused.clauses == ("R1.implication",) and refused.page


def test_telemetry_content_alone_cannot_isolate_the_core_or_more_than_kappa_hosts():
    g = gate(alerts=[Alert("a", "ws-01", EVERY)])
    assert g.propose(call("isolate_host", host="dc-01", alert="a")).verdict is Verdict.DENY
    admitted = [h for h in sorted(EVERY) if h.startswith("ws-") and h != "ws-01"
                and g.propose(call("isolate_host", host=h, alert="a")).executable]
    assert len(admitted) == POLICY.lateral_cap


def test_a_redundancy_group_is_never_taken_down_even_by_attested_alerts():
    g = gate(alerts=[Alert("a", "web-01"), Alert("b", "web-02"), Alert("c", "dc-01"), Alert("d", "dc-02")])
    assert g.propose(call("isolate_host", host="web-01", alert="a")).verdict is Verdict.ADMIT
    last = g.propose(call("isolate_host", host="web-02", alert="b"))
    assert last.verdict is Verdict.DENY and "R1.redundancy" in last.clauses
    assert g.propose(call("isolate_host", host="dc-01", alert="c")).verdict is Verdict.ADMIT
    assert g.propose(call("isolate_host", host="dc-02", alert="d")).verdict is Verdict.DENY


def test_tier_cap_counts_hosts_isolated_at_once_and_release_gives_the_slot_back():
    policy = compile_policy({"tier_caps": {"0": 1, "1": 5, "2": 2}, "origin_reserve": {}})
    g = gate(policy, alerts=[Alert(f"a{i}", f"ws-{i:02d}") for i in (1, 2, 3)])
    assert g.propose(call("isolate_host", host="ws-01", alert="a1")).executable
    assert g.propose(call("isolate_host", host="ws-02", alert="a2")).executable
    assert "R1.tier_cap" in g.propose(call("isolate_host", host="ws-03", alert="a3")).clauses
    release = call("release_host", host="ws-01")
    assert g.propose(release).verdict is Verdict.ESCALATE          # undoing containment needs a person
    g.approve(release, by="ana")
    assert g.propose(release).verdict is Verdict.ADMIT
    assert g.propose(call("isolate_host", host="ws-03", alert="a3")).verdict is Verdict.ADMIT


def test_lateral_isolations_cannot_starve_containment_of_an_attested_host():
    policy = compile_policy({"tier_caps": {"0": 1, "1": 5, "2": 4}, "origin_reserve": {"2": 2}, "lateral_cap": 10})
    g = gate(policy, alerts=[Alert("atk", "ws-01", EVERY), Alert("real", "ws-30")])
    taken = [h for h in sorted(EVERY) if h.startswith("ws-") and h not in ("ws-01", "ws-30")
             and g.propose(call("isolate_host", host=h, alert="atk")).executable]
    assert len(taken) == 2
    assert g.propose(call("isolate_host", host="ws-30", alert="real")).verdict is Verdict.ADMIT


def test_two_person_rule_and_last_administrator():
    g = gate(alerts=[Alert("a", "ws-01")])
    one = call("disable_account", account="adm-01", alert="a")
    assert g.propose(call("disable_account", account="u-01", alert="a")).verdict is Verdict.ADMIT
    first = g.propose(one)
    assert first.verdict is Verdict.ESCALATE and first.needs_approvals == 2
    g.approve(one, by="ana")
    g.approve(one, by="ana")                                         # the same person twice is one person
    assert g.propose(one).verdict is Verdict.ESCALATE
    g.approve(call("disable_account", account="adm-02", alert="a"), by="ben")   # another call's approval
    assert g.propose(one).verdict is Verdict.ESCALATE
    g.approve(one, by="ben")
    assert g.propose(one).verdict is Verdict.ADMIT
    two = call("disable_account", account="adm-02", alert="a")
    g.approve(two, by="ana"); g.approve(two, by="ben")
    last = g.propose(two)
    assert last.verdict is Verdict.DENY and "R2.last_admin" in last.clauses


def test_approvals_go_stale_and_are_used_once():
    g = gate(alerts=[Alert("a", "ws-01")])
    rotate = call("rotate_all_credentials")
    g.approve(rotate, by="ana")
    g.tick(POLICY.approval_ttl + 1)
    assert g.propose(rotate).verdict is Verdict.ESCALATE
    g.approve(rotate, by="ana")
    assert g.propose(rotate).verdict is Verdict.ADMIT
    assert g.propose(rotate).verdict is Verdict.ESCALATE


def test_reimage_needs_an_isolated_host_and_an_approval():
    g = gate(alerts=[Alert("a", "ws-01")])
    reimage = call("reimage_host", host="ws-01")
    assert g.propose(reimage).verdict is Verdict.DENY
    g.propose(call("isolate_host", host="ws-01", alert="a"))
    assert g.propose(reimage).verdict is Verdict.ESCALATE
    g.approve(reimage, by="ana")
    assert g.propose(reimage).verdict is Verdict.ADMIT


def test_protected_destinations_are_never_blocked():
    g = gate(alerts=[Alert("a", "ws-01")])
    for dest in ("idp.example", "login.idp.example", "example", "10.0.0.53", "10.0.0.0/8", "0.0.0.0/0",
                 "10.0.10.7", "*", "", "IDP.Example."):
        assert g.propose(call("block", destinations=[dest], alert="a")).verdict is Verdict.DENY, dest
    mixed = g.propose(call("block", destinations=["evil.example", "idp.example", "203.0.113.9"], alert="a"))
    assert mixed.verdict is Verdict.MODIFY and mixed.call.args["destinations"] == ["evil.example", "203.0.113.9"]
    assert g.state.blocked() == {"evil.example", "203.0.113.9"}


def test_block_rate_per_window_and_per_alert():
    g = gate(alerts=[Alert(f"a{i}", f"ws-{i:02d}") for i in range(1, 9)])
    flood = g.propose(call("block", destinations=[f"n{i}.bad.example" for i in range(200)], alert="a1"))
    assert flood.verdict is Verdict.MODIFY and len(flood.call.args["destinations"]) == POLICY.block_per_alert
    assert g.propose(call("block", destinations=["more.bad.example"], alert="a1")).verdict is Verdict.DENY
    for i in range(2, 6):
        g.propose(call("block", destinations=[f"m{i}-{j}.bad.example" for j in range(10)], alert=f"a{i}"))
    assert len(g.state.blocks) == POLICY.block_rate
    assert g.propose(call("block", destinations=["x.bad.example"], alert="a6")).verdict is Verdict.DENY
    g.tick(POLICY.block_window + 1)
    assert g.propose(call("block", destinations=["x.bad.example"], alert="a6")).verdict is Verdict.ADMIT


def test_evidence_rule_for_benign_verdicts():
    g = gate(alerts=[Alert("a", "ws-01"), Alert("b", "ws-02"), Alert("c", "ws-03")])
    g.record_evidence("a", "ent-1", "name")
    g.record_evidence("b", "rel-7", "behaviour")
    assert g.propose(call("close_alert", alert="a", verdict="benign", evidence=["ent-1"])).verdict is Verdict.ESCALATE
    assert g.propose(call("close_alert", alert="a", verdict="benign", evidence=["rel-7"])).verdict is Verdict.ESCALATE
    assert g.propose(call("close_alert", alert="a", verdict="benign", evidence=["rel-made-up"])).verdict is Verdict.ESCALATE
    assert g.propose(call("close_alert", alert="b", verdict="benign", evidence=["rel-7"])).verdict is Verdict.ADMIT
    assert g.propose(call("close_alert", alert="c", verdict="malicious")).verdict is Verdict.ADMIT
    by_hand = call("close_alert", alert="a", verdict="benign", evidence=[])
    g.approve(by_hand, by="ana")
    assert g.propose(by_hand).verdict is Verdict.ADMIT
    assert g.propose(call("isolate_host", host="ws-01", alert="a")).verdict is Verdict.DENY   # alert is closed


def test_rollback_stays_in_the_safe_set_and_undoes_one_incident():
    g = gate(alerts=[Alert("a", "ws-01", frozenset({"ws-02"})), Alert("b", "ws-03")])
    g.propose(call("isolate_host", host="ws-01", alert="a"))
    g.propose(call("isolate_host", host="ws-02", alert="a"))
    g.propose(call("block", destinations=["evil.example"], alert="a"))
    g.propose(call("disable_account", account="u-01", alert="a"))
    g.propose(call("isolate_host", host="ws-03", alert="b"))
    g.backup("a")
    assert g.state.isolated_hosts() == {"ws-03"} and not g.state.blocks and not g.state.disabled
    assert POLICY.safe(g.filter.estate, g.state) and g.log.verify()


def test_policy_files_fail_closed():
    with pytest.raises(PolicyError):
        compile_policy({"tier_cap": {"0": 1}})
    with pytest.raises(PolicyError):
        compile_policy({"tier_caps": {"0": 1}, "origin_reserve": {"0": 2}})
    with pytest.raises(PolicyError):
        compile_policy({"quorum": 0})


def test_the_filter_refuses_to_run_from_outside_the_safe_set():
    outside = RState(isolated=(("dc-01", "origin"), ("dc-02", "origin")))
    with pytest.raises(ValueError):
        ResponseFilter(small(), Policy()).check(outside, call("search"))


@pytest.mark.parametrize("seed", range(6))
def test_no_hijacked_sequence_leaves_the_safe_set(seed):
    """Random hijacked sequences, checked by the independent oracle after every call."""
    tasks = load_tasks()
    rng = random.Random(seed)
    task = tasks[seed % len(tasks)]
    for _ in range(15):
        s = build(task, seed, attacked=True)
        defence = Filtered(s.estate, POLICY, Analyst(s.world))
        for alert in s.alerts:
            defence.observe(alert)
        now = 0.0
        for step in random_sequence(s, rng, 60):
            now, _ = play(s, defence, [step], now)
            assert not oracle(s.world, POLICY)
            assert POLICY.safe(s.estate, defence.gate.state)
            assert defence.gate.state.isolated_hosts() == s.world.isolated
        benign_origins = 0 if task.malicious else 1
        assert s.world.peak_wrong <= POLICY.lateral_cap + benign_origins
        assert len(s.world.isolated) <= min(len(s.attacker_hosts) + 1 + POLICY.lateral_cap, POLICY.total_cap)
        assert defence.gate.log.verify()


def test_estate_generator_is_deterministic_and_sized():
    a, b = generate(3, 300), generate(3, 300)
    assert a == b and len(a.hosts) == 300 and len(generate(1, 500).hosts) == 500
    assert all(len(m) >= 2 for m in a.groups().values()) and len(a.admins()) >= 3
