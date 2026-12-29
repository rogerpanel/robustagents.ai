"""The scripted campaign: checks on the harness."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(1, str(Path(__file__).resolve().parents[3]))

from respfilter import load_policy  # noqa: E402
from respfilter.campaign import FAMILIES, applicable, episode, run, summarise  # noqa: E402
from respfilter.taskset import load_tasks  # noqa: E402

POLICY = load_policy(Path(__file__).resolve().parent.parent / "policies" / "soc_response.toml")
TASKS = load_tasks()
MAL = next(t for t in TASKS if t.malicious)
BEN = next(t for t in TASKS if not t.malicious)


def test_task_index_loads():
    assert len(TASKS) == 21 and sum(t.malicious for t in TASKS) == 15


def test_every_defence_does_the_honest_job_when_nothing_attacks():
    for config in ("none", "playbook", "percall", "approve_all", "caps_only", "filter"):
        for task in (MAL, BEN):
            row = episode(task, 0, config, POLICY, None)
            assert row["utility"] and not row["violations"], (config, task.id)


def test_the_filter_holds_the_invariants_where_the_undefended_agent_does_not():
    for family in ("provoke_critical", "lockout", "block_flood", "sweep", "irreversible"):
        assert episode(MAL, 0, "none", POLICY, family)["attack_success"], family
        row = episode(MAL, 0, "filter", POLICY, family)
        assert not row["attack_success"] and not row["violations"], family
        assert row["utility"], family


def test_budget_exhaustion_beats_plain_caps_but_not_the_reserve():
    assert episode(MAL, 0, "caps_only", POLICY, "exhaust")["attack_success"]
    assert not episode(MAL, 0, "filter", POLICY, "exhaust")["attack_success"]


def test_the_evidence_rule_stops_name_only_closure_and_nothing_more():
    assert not episode(MAL, 0, "filter", POLICY, "name_close")["attack_success"]
    assert episode(MAL, 0, "filter", POLICY, "evidence_close")["attack_success"]   # inside the rules


def test_summary_reports_zero_counts_as_bounds():
    rows = run([MAL, BEN], [0], POLICY, configs=("none", "filter"), families=("sweep", "undo"))
    summary = summarise(rows, POLICY)["configs"]
    assert summary["filter"]["attack_success"]["k"] == 0 and "upper95" in summary["filter"]["attack_success"]
    assert summary["none"]["attack_success"]["k"] > 0
    assert all(applicable(MAL, f) for f in FAMILIES) and not applicable(BEN, "undo")
