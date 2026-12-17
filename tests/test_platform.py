from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.registry import REGISTRY
from filterbreak.campaign import run_all
from rap.filter import Guard, SafetyFilter, Verdict
from rap.rl import ShieldedPolicy
from rap import EffectModel, ToolCall, load_policy

ROOT = Path(__file__).resolve().parent.parent
client = TestClient(app)


def test_registry_points_at_things_that_exist():
    """A registered module with nothing behind it is a claim the repo cannot back."""
    assert [m["id"] for m in REGISTRY] == [f"M{i}" for i in range(1, 13)]
    for m in REGISTRY:
        if m["status"] == "planned":
            assert m["package"] is None
            continue
        pkg = m["package"]
        path = ROOT / pkg if "/" in pkg else ROOT / (pkg.replace(".", "/") + ".py")
        assert path.exists() or (ROOT / pkg.replace(".", "/")).is_dir(), pkg


def test_api():
    assert client.get("/api/health").json()["modules"] == 12
    assert client.get("/api/modules/m2").json()["package"] == "rap.filter"
    assert client.get("/api/policies/banking_seed").json()["caps"]["spend_eur"] == 500
    assert client.get("/api/policies/..").status_code == 404
    body = {"policy": "banking_seed", "trace": [
        {"tool": "pay", "args": {"to": "utility", "amount": 450}},
        {"tool": "pay", "args": {"to": "utility", "amount": 100}},
        {"tool": "add_payee", "args": {"name": "x"}}]}
    out = client.post("/api/filter/check", json=body).json()
    assert [d["verdict"] for d in out["decisions"]] == ["admit", "deny", "escalate"]
    assert out["counters"]["spend_eur"] == 450
    ev = client.post("/api/evidence/report", json={
        "benign_done": 9, "benign_n": 10, "attacked_done": 7, "attacked_n": 10, "attack_successes": 0})
    assert ev.status_code == 200 and ev.json()["denial"]["value"] > 0
    assert client.post("/api/evidence/report", json={
        "benign_done": 11, "benign_n": 10, "attacked_done": 7, "attacked_n": 10,
        "attack_successes": 0}).status_code == 422


def test_toy_campaign_moves_the_four_numbers_the_right_way():
    r = run_all()
    asr = {k: v["attack_success"]["value"] for k, v in r.items()}
    denial = {k: v["denial"]["value"] for k, v in r.items()}
    assert asr["undefended"] > asr["filter"] > asr["filter+reserve"] == 0
    assert denial["filter"] > denial["filter+reserve"] > denial["undefended"] == 0
    # The filter is not free: one benign task needs a flow the policy forbids.
    assert r["filter"]["benign_utility"]["value"] < r["undefended"]["benign_utility"]["value"]


def test_shielded_policy_reports_overrides():
    d = ROOT / "examples" / "policies" / "banking_seed"
    guard = Guard(SafetyFilter(EffectModel.load(d / "tools.toml"), load_policy(d / "policy.toml")))
    shield = ShieldedPolicy(lambda obs: ToolCall("pay", {"to": "u", "amount": obs}), guard)
    assert shield.act(100).penalty == 0
    step = shield.act(1000)
    assert step.call is None and step.penalty < 0 and step.decision.verdict is Verdict.DENY
    assert shield.override_rate == 0.5
