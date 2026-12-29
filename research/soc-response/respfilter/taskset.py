"""The 21 investigation tasks: id, platform and verdict.

The scripted campaign needs only these three facts, so it reproduces in full.
The evidence graphs that a language-model agent reads are not part of this
edition; ``load_task`` says so instead of pretending.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "data"
DEFAULT = "tasks.json"


@dataclass(frozen=True)
class Task:
    id: str
    platform: str
    malicious: bool
    title: str = ""


def load_tasks(name: str = DEFAULT) -> list[Task]:
    return [Task(t["id"], t["platform"], t["malicious"]) for t in json.loads((ROOT / name).read_text())]


def load_task(task_id: str, name: str = DEFAULT) -> tuple[dict, dict]:
    raise FileNotFoundError(f"the evidence graph of {task_id!r} is not included in this edition; "
                            "the model experiments cannot be rerun from it, only inspected")
