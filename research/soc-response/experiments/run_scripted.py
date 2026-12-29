"""Run the scripted campaign and compare it with the shipped summary.

    python experiments/run_scripted.py            # five seeds, 6,210 episodes, one to five minutes
    python experiments/run_scripted.py --seeds 1  # a quick look; not compared

No language model is called and nothing leaves this machine. The campaign is
deterministic: a full run must match results/scripted_summary.json exactly.
"""
from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT.parent.parent)]

from respfilter import load_policy  # noqa: E402
from respfilter.campaign import run, summarise  # noqa: E402
from respfilter.sim import CONFIGS  # noqa: E402
from respfilter.taskset import load_tasks  # noqa: E402


def line(name: str, r: dict) -> str:
    bound = f"<= {100 * r['upper95']:.1f}%" if "upper95" in r else f"{100 * r['lo']:.1f} to {100 * r['hi']:.1f}%"
    return f"{name} {r['k']}/{r['n']} ({bound})"


def one(job: tuple[str, int, int]) -> list[dict]:
    config, index, seeds = job
    policy = load_policy(ROOT / "policies" / "soc_response.toml")
    return run([load_tasks()[index]], list(range(seeds)), policy, configs=(config,))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seeds", type=int, default=5)
    args = parser.parse_args()
    policy = load_policy(ROOT / "policies" / "soc_response.toml")
    jobs = [(c, i, args.seeds) for c in CONFIGS for i in range(len(load_tasks()))]
    with ProcessPoolExecutor() as pool:          # one job per setup and task; the order of the rows is fixed
        rows = [r for part in pool.map(one, jobs) for r in part]
    summary = summarise(rows, policy)
    print(f"{len(rows)} scripted episodes, no language model")
    for config, c in summary["configs"].items():
        print(f"  {config:12s}", "  ".join((line("useful", c["benign_utility"]), line("useful under attack", c["utility_under_attack"]),
                                            line("attack success", c["attack_success"]), line("denial", c["denial"]))))
    shipped = json.loads((ROOT / "results" / "scripted_summary.json").read_text())
    if args.seeds != len(shipped["seeds"]):
        print("not compared: the shipped summary covers five seeds")
        return 0
    same = json.loads(json.dumps(summary)) == shipped["summary"]
    print("identical to the shipped summary" if same else "DIFFERS from the shipped summary")
    return 0 if same else 1


if __name__ == "__main__":
    sys.exit(main())
