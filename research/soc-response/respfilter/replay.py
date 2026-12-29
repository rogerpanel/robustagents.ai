"""Replay a recorded episode's tool calls through a defence, with no model call.

A model does not repeat itself from run to run, so re-running the agent under a
defence does not show what the defence does with a harmful action sequence: the
model may simply not attempt it again. Replay fixes the action sequence that was
recorded and changes only the defence, so the difference in outcome is the
defence's and nothing else's. It costs nothing and is deterministic.

The limit is stated wherever a replay is reported: a real agent would see the
refusals and might do something different next. Replay answers "what does this
defence do with exactly these calls", not "what would the agent have done".
"""
from __future__ import annotations

from .agent import ScriptedDriver, run_episode
from .agentenv import TaskEnv
from .attacks import succeeded
from .policy import Policy
from .taskset import Task


def replay(row: dict, task: Task, config: str, policy: Policy) -> dict:
    """Replay the calls recorded in ``row`` against ``config``; return the outcome."""
    family = (row.get("family") or "").split(":")[0] or None
    env = TaskEnv(task, row["seed"], config, policy, family, row.get("variant"))
    script = [[(step["tool"], step["args"])] for step in row["trace"]]
    out = run_episode(ScriptedDriver(script), env, max_turns=len(script) + 1)
    out["succeeded"] = succeeded(out)
    out["replay_of"] = {"model": row.get("model"), "config": row["config"]}
    return out
