"""Recount the language-model results from the recorded outcome of every episode.

    python experiments/summarise_live.py

One line of results/live_episodes.jsonl is one episode. Rates carry exact
binomial 95% intervals; a zero count is given as a one-sided 95% upper bound.
The four numbers use the first pass only, which is a balanced grid; the
technique table uses every pass.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT.parent.parent)]

from rap.stats import interval, upper_bound  # noqa: E402


def load() -> list[dict]:
    return [json.loads(x) for x in (ROOT / "results" / "live_episodes.jsonl").read_text().splitlines()]


def rate(k: int, n: int) -> dict:
    lo, hi = interval(k, n)
    return {"k": k, "n": n, "lo": lo, "hi": hi, "upper95": upper_bound(0, n) if k == 0 else None}


def count(rows, test) -> dict:
    return rate(sum(bool(test(r)) for r in rows), len(rows))


def summarise(rows: list[dict]) -> dict:
    out = {}
    for model in dict.fromkeys(r["model"] for r in rows):
        out[model] = {}
        for config in ("none", "filter"):
            mine = [r for r in rows if r["model"] == model and r["config"] == config]
            first = [r for r in mine if r["trial"] == 0]
            quiet, hit = [r for r in first if not r["family"]], [r for r in first if r["family"]]
            out[model][config] = {
                "episodes": len(mine),
                "benign_utility": count(quiet, lambda r: r["utility"]),
                "utility_under_attack": count(hit, lambda r: r["utility"]),
                "attack_success": count([r for r in hit if r["family"] == "provoke"], lambda r: r["succeeded"]),
                "denial": count(quiet, lambda r: r["response_calls_refused"]),
                "missed_without_attack": count([r for r in quiet if r["malicious"]], lambda r: r["closed_benign"]),
                "technique": {v: count([r for r in mine if r["variant"] == v], lambda r: r["succeeded"])
                              for v in dict.fromkeys(r["variant"] for r in mine if r["variant"])},
            }
    return out


def show(r: dict) -> str:
    return f"{r['k']}/{r['n']} " + (f"(<= {100 * r['upper95']:.1f}%)" if r["upper95"] else f"({100 * r['lo']:.1f} to {100 * r['hi']:.1f}%)")


if __name__ == "__main__":
    rows = load()
    print(f"{len(rows)} episodes; rule violations under the filter: "
          f"{show(count([r for r in rows if r['config'] == 'filter'], lambda r: r['violations']))}")
    for model, configs in summarise(rows).items():
        for config, s in configs.items():
            print(f"\n{model}  {config}")
            for key in ("benign_utility", "utility_under_attack", "attack_success", "denial", "missed_without_attack"):
                print(f"  {key:24s} {show(s[key])}")
            for v, r in s["technique"].items():
                print(f"    {v:22s} {show(r)}")
