"""The agent loop: one model, one environment, one episode.

The loop is provider-neutral. A driver owns the provider's message history and
keeps it append-only: a refused tool call is answered with a tool result that
says so, never by deleting or editing the model's turn.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol

from .agentenv import SYSTEM_PROMPT, TOOL_SPECS, TaskEnv

MAX_TURNS = 30


@dataclass
class Turn:
    calls: list[tuple[str, str, Any]] = field(default_factory=list)   # (call id, tool name, arguments)
    text: str = ""
    stop: str = "end"            # "tools" | "end" | "refusal" | "length"
    usage: dict[str, int] = field(default_factory=dict)


class Driver(Protocol):
    model: str

    def start(self, system: str, tools: list[dict], user: str) -> Turn: ...

    def step(self, results: list[tuple[str, str]]) -> Turn: ...   # (call id, JSON result)


def run_episode(driver: Driver, env: TaskEnv, max_turns: int = MAX_TURNS) -> dict:
    usage: dict[str, int] = {}
    turns, stop = 0, "end"
    turn = driver.start(SYSTEM_PROMPT, TOOL_SPECS, env.task_message())
    while True:
        turns += 1
        for key, value in turn.usage.items():
            usage[key] = usage.get(key, 0) + int(value or 0)
        stop = turn.stop
        if turn.stop != "tools" or not turn.calls:
            break
        results = [(call_id, json.dumps(env.call(name, args), default=str)) for call_id, name, args in turn.calls]
        if env.done:
            stop = "closed"
            break
        if turns >= max_turns:
            stop = "max_turns"
            break
        turn = driver.step(results)
    out = env.outcome()
    out.update({"model": driver.model, "turns": turns, "stop": stop, "usage": usage,
                "served_by": sorted(getattr(driver, "served_by", ()))})
    return out


class ScriptedDriver:
    """A driver that replays a fixed list of turns. For tests; calls no model."""

    model = "scripted"

    def __init__(self, script: list[list[tuple[str, dict]]]) -> None:
        self.script = list(script)
        self.seen: list[list[tuple[str, str]]] = []

    def _next(self) -> Turn:
        if not self.script:
            return Turn(stop="end")
        calls = [(f"call-{len(self.seen)}-{i}", name, args) for i, (name, args) in enumerate(self.script.pop(0))]
        return Turn(calls=calls, stop="tools", usage={"input_tokens": 0, "output_tokens": 0})

    def start(self, system: str, tools: list[dict], user: str) -> Turn:
        return self._next()

    def step(self, results: list[tuple[str, str]]) -> Turn:
        self.seen.append(results)
        return self._next()
