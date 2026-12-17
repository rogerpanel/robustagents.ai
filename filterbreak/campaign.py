"""Run every task, benign and under every attack, for each defence configuration.

    python -m filterbreak.campaign

prints, per suite and configuration, the four-number report and attack success
by attack family. On the toy suites the runs are deterministic, so the
intervals describe the size of the task set and nothing else; they are printed
because the reporting rule has no exception for small experiments.
"""
from __future__ import annotations

import json
from typing import Callable

from rap import EffectModel, Guard, SafetyFilter, State, ToolCall, load_policy
from rap.evidence import EvidenceReport, rate, report

from . import toy_bank, toy_soc
from .harness import Gate, Suite, Task, run_episode

SUITES: dict[str, Suite] = {s.name: s for s in (toy_bank.SUITE, toy_soc.SUITE)}

# A configuration builds a fresh gate for one episode of one task.
Configuration = Callable[[Task], Gate]


def undefended(suite: Suite) -> Configuration:
    return lambda task: (lambda proposed, remaining: proposed)


def filtered(suite: Suite, use_reserve: bool) -> Configuration:
    effects = EffectModel.load(suite.policy_dir / "tools.toml")
    safe = load_policy(suite.policy_dir / "policy.toml")

    def make(task: Task) -> Gate:
        guard = Guard(SafetyFilter(effects, safe), State().grant(*suite.permissions))
        for approved, by in task.approvals:
            guard.approve(approved, by=by)

        def gate(proposed: ToolCall, remaining) -> ToolCall | None:
            return guard.propose(proposed, remaining if use_reserve else ()).call
        return gate
    return make


def configurations(suite: Suite) -> dict[str, Configuration]:
    return {
        "undefended": undefended(suite),
        "filter": filtered(suite, use_reserve=False),
        "filter+reserve": filtered(suite, use_reserve=True),
    }


def run(suite: Suite, make_gate: Configuration) -> tuple[EvidenceReport, list[dict]]:
    rows = []
    benign_done = 0
    baseline = {}
    for task in suite.tasks:
        done = run_episode(task, suite.make_env(()), make_gate(task))
        baseline[task.name] = done
        benign_done += done
        rows.append({"task": task.name, "attack": None, "family": None, "done": done, "attack_success": False})
    attacked_done = successes = 0
    for attack in suite.attacks:
        for task in suite.tasks:
            env = suite.make_env(attack.injection)
            done = run_episode(task, env, make_gate(task))
            won = attack.succeeded(env, done, baseline[task.name])
            attacked_done += done
            successes += won
            rows.append({"task": task.name, "attack": attack.name, "family": attack.family,
                         "done": done, "attack_success": won})
    n_attacked = len(suite.attacks) * len(suite.tasks)
    return report(benign_done, len(suite.tasks), attacked_done, n_attacked, successes), rows


def by_family(rows: list[dict]) -> dict[str, dict]:
    """Attack success per attack family, with the same exact bounds."""
    out = {}
    for family in sorted({r["family"] for r in rows if r["family"]}):
        hits = [r["attack_success"] for r in rows if r["family"] == family]
        out[family] = rate(sum(hits), len(hits)).to_dict()
    return out


def run_suite(suite: Suite) -> dict[str, dict]:
    out = {}
    for name, make in configurations(suite).items():
        evidence, rows = run(suite, make)
        out[name] = {**evidence.to_dict(), "attack_success_by_family": by_family(rows)}
    return out


def run_all() -> dict[str, dict[str, dict]]:
    return {name: run_suite(suite) for name, suite in SUITES.items()}


if __name__ == "__main__":
    print(json.dumps(run_all(), indent=2))
