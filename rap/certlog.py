"""Hash-chained certificate log.

Each entry commits to the one before it, so a log that verifies has not been
edited, reordered or truncated in the middle. Truncation at the tail is only
detectable against a head hash published elsewhere; ``head`` is that hash.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Iterable

GENESIS = "0" * 64


def _digest(prev: str, record: Any) -> str:
    body = json.dumps(record, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(f"{prev}\n{body}".encode()).hexdigest()


class CertificateLog:
    def __init__(self, entries: Iterable[dict] = ()) -> None:
        self.entries: list[dict] = list(entries)

    @property
    def head(self) -> str:
        return self.entries[-1]["hash"] if self.entries else GENESIS

    def append(self, record: Any) -> dict:
        prev = self.head
        entry = {"index": len(self.entries), "prev": prev, "record": record,
                 "hash": _digest(prev, record)}
        self.entries.append(entry)
        return entry

    def verify(self) -> bool:
        prev = GENESIS
        for index, entry in enumerate(self.entries):
            if entry.get("index") != index or entry.get("prev") != prev:
                return False
            if entry.get("hash") != _digest(prev, entry.get("record")):
                return False
            prev = entry["hash"]
        return True

    def __len__(self) -> int:
        return len(self.entries)
