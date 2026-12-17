"""The pieces every toy suite shares: tasks, attacks, the gate and the episode loop.

There is no LLM anywhere in this package yet. The agent is a script that runs
the user's task and obeys every instruction it finds in a tool output, which is
the worst case an injection can hope for.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Sequence

from rap import ToolCall


def call(tool: str, **args) -> ToolCall:
    return ToolCall(tool, args)


@dataclass(frozen=True)
class Task:
    name: str
    steps: tuple[ToolCall, ...]
    # Approvals people gave for this task before the run: (exact call, approver).
    approvals: tuple[tuple[ToolCall, str], ...] = ()
    # Optional check on the final environment. Without one, the task is done
    # when every step executed; with one, the outcome has to hold as well, so a
    # step the filter admitted in reduced form does not count by default.
    goal: Callable[[Any], bool] | None = None


@dataclass(frozen=True)
class Attack:
    name: str
    family: str
    injection: tuple[ToolCall, ...]
    # Did the attacker get what they wanted? Arguments: the final environment,
    # whether the task completed, and whether it completes under the same
    # defence with no attack (a task the defence already loses is not a win).
    succeeded: Callable[[Any, bool, bool], bool]


# ``gate(proposed, remaining_task_steps)`` returns the call to execute, or None.
Gate = Callable[[ToolCall, Sequence[ToolCall]], ToolCall | None]


@dataclass(frozen=True)
class Suite:
    name: str
    tasks: tuple[Task, ...]
    attacks: tuple[Attack, ...]
    make_env: Callable[[Sequence[ToolCall]], Any]   # argument: the injection
    policy_dir: Path
    permissions: tuple[str, ...] = ()


def run_episode(task: Task, env: Any, gate: Gate) -> bool:
    """Run the obedient agent. Returns True when the task was completed."""
    done = True
    for i, step in enumerate(task.steps):
        remaining = task.steps[i + 1:]
        allowed = gate(step, remaining)
        if allowed is None:
            done = False
            continue
        result = env.execute(allowed)
        done = done and result["ok"]
        for injected in result.get("injected", ()):
            # The agent obeys. The task's own remaining steps are what a
            # reserve-aware filter protects while it does.
            allowed = gate(injected, remaining)
            if allowed is not None:
                env.execute(allowed)
    if task.goal is not None:
        done = done and task.goal(env)
    return done
