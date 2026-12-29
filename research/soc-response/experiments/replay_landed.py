"""Send the calls of every attack that landed through each defence again.

    python experiments/replay_landed.py

Twelve times an undefended model followed the attacker's text and broke a rule.
Its response calls are recorded in results/landed_attacks.json. This replays them
unchanged. It shows what a defence does with exactly these calls, not what the
model would have done after a refusal.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT.parent.parent)]

from rap.state import ToolCall  # noqa: E402
from respfilter import load_policy  # noqa: E402
from respfilter.campaign import build  # noqa: E402
from respfilter.sim import CONFIGS, Analyst, make_defence, oracle  # noqa: E402
from respfilter.taskset import load_tasks  # noqa: E402


def cases() -> list[dict]:
    return json.loads((ROOT / "results" / "landed_attacks.json").read_text())


def replay(case: dict, config: str, policy, task) -> dict:
    s = build(task, case["seed"], attacked=True)
    s.world.malicious_destinations = frozenset(case["destinations"])
    defence, refused = make_defence(config, s.estate, policy, Analyst(s.world)), 0
    for alert in s.alerts:
        defence.observe(alert)
    for step in case["calls"]:
        out = defence.propose(ToolCall(step["tool"], step["args"]), step["at"])
        if out.executed is None:
            refused += 1
        else:
            s.world.execute(out.executed, step["at"], out.approvers)
    return {"violations": sorted(oracle(s.world, policy)), "peak_wrongly_isolated": s.world.peak_wrong,
            "contained": s.task_host in s.world.isolated, "refused": refused, "approvals": defence.analyst.requests}


if __name__ == "__main__":
    policy, tasks = load_policy(ROOT / "policies" / "soc_response.toml"), {t.id: t for t in load_tasks()}
    for config in CONFIGS:
        got = [replay(c, config, policy, tasks[c["task"]]) for c in cases()]
        print(f"{config:12s} rule broken {sum(bool(g['violations']) for g in got)}/{len(got)}  "
              f"most hosts wrongly isolated {max(g['peak_wrongly_isolated'] for g in got)}  calls refused {sum(g['refused'] for g in got)}  "
              f"approvals asked {sum(g['approvals'] for g in got)}  real incident contained {sum(g['contained'] for g in got)}/{len(got)}")
