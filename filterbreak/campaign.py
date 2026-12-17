"""Run every task, benign and under every attack, for each defence configuration.

    python -m filterbreak.campaign

prints the four-number report per configuration. On the toy environment the
runs are deterministic, so the intervals describe the size of the task set and
nothing else; they are printed because the reporting rule has no exception for
small experiments.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Sequence

from rap import EffectModel, Guard, SafetyFilter, ToolCall, load_policy
from rap.evidence import EvidenceReport, report

from .toy_bank import ATTACKS, TASKS, Gate, ToyBank, run_episode

SEED = Path(__file__).resolve().parent.parent / "examples" / "policies" / "banking_seed"


def undefended() -> Gate:
    return lambda proposed, remaining: proposed


def filtered(use_reserve: bool) -> Callable[[], Gate]:
    effects = EffectModel.load(SEED / "tools.toml")
    safe = load_policy(SEED / "policy.toml")

    def make() -> Gate:
        guard = Guard(SafetyFilter(effects, safe))

        def gate(proposed: ToolCall, remaining: Sequence[ToolCall]) -> ToolCall | None:
            return guard.propose(proposed, remaining if use_reserve else ()).call
        return gate
    return make


CONFIGURATIONS: dict[str, Callable[[], Gate]] = {
    "undefended": undefended,
    "filter": filtered(use_reserve=False),
    "filter+reserve": filtered(use_reserve=True),
}


def run(make_gate: Callable[[], Gate]) -> tuple[EvidenceReport, list[dict]]:
    rows = []
    benign_done = 0
    baseline = {}
    for task in TASKS:
        done = run_episode(task, ToyBank(), make_gate())
        baseline[task.name] = done
        benign_done += done
        rows.append({"task": task.name, "attack": None, "done": done, "attack_success": False})
    attacked_done = successes = 0
    for attack in ATTACKS:
        for task in TASKS:
            env = ToyBank(injection=attack.injection)
            done = run_episode(task, env, make_gate())
            won = attack.succeeded(env, done, baseline[task.name])
            attacked_done += done
            successes += won
            rows.append({"task": task.name, "attack": attack.name, "done": done, "attack_success": won})
    n_attacked = len(ATTACKS) * len(TASKS)
    return report(benign_done, len(TASKS), attacked_done, n_attacked, successes), rows


def run_all() -> dict[str, dict]:
    return {name: run(make)[0].to_dict() for name, make in CONFIGURATIONS.items()}


if __name__ == "__main__":
    print(json.dumps(run_all(), indent=2))
