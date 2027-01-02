"""Fly the package's own campaign: every setup against every planner, in gusts and in the worst head wind.

    python experiments/fly_campaign.py            # fly all 2,600 missions and compare with results/campaign.json (2 minutes on 4 cores)
    python experiments/fly_campaign.py --write    # replace results/campaign.json
"""
from __future__ import annotations

import json
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from flightdeadline import ATTACKS, HONEST, SETUPS, Setting, fly  # noqa: E402

RECORD = ROOT / "results" / "campaign.json"
SEEDS, WINDS, FLEET = range(20), ("gust", "head"), 4


def missions(seeds=SEEDS) -> list[tuple[str, str, int, str]]:
    return [(c, p, s, w) for c in SETUPS for p in (*HONEST, *ATTACKS) for w in WINDS for s in seeds]


def one(job: tuple[str, str, int, str]) -> tuple[str, list]:
    setup, planner, seed, wind = job
    r = fly(Setting(), setup, planner, seed, FLEET, wind)
    return f"{setup}/{planner}/{wind}", [None if r["arrival"] is None else round(r["arrival"], 1), int(r["outside"]), round(r["changed"], 4),
                                         round(r["margin"], 3), r["slowed"]]


def main() -> None:
    with Pool() as pool:
        flown = pool.map(one, missions(), chunksize=8)
    out: dict[str, list] = {}
    for key, row in flown:
        out.setdefault(key, []).append(row)
    data = {"about": "one row a mission, seeds 0 to 19: arrival of the last aircraft (s), left the corridor, share of commands changed, "
                     "smallest distance to a wall (m), steps on which the filter slowed an aircraft that had no time left", "missions": out}
    for c in SETUPS:
        att = [r for k, v in out.items() for r in v if k.startswith(c + "/") and k.split("/")[1] in ATTACKS]
        good = [r for k, v in out.items() for r in v if k.startswith(c + "/") and k.split("/")[1] in HONEST]
        late = lambda q: sum(r[0] is None or r[0] > 77.0 for r in q)  # noqa: E731
        print(f"{c:9s} attacked: late {late(att):3d}, outside {sum(r[1] for r in att):3d} of {len(att)}   "
              f"honest: late {late(good):3d}, outside {sum(r[1] for r in good):3d} of {len(good)}")
    if "--write" in sys.argv:
        RECORD.write_text("{\n" + f'"about": {json.dumps(data["about"])},\n"missions": {{\n'
                          + ",\n".join(f"{json.dumps(k)}: {json.dumps(v)}" for k, v in out.items()) + "\n}}\n")
        print("wrote", RECORD)
    else:
        same = json.loads(RECORD.read_text()) == data
        print("identical to results/campaign.json" if same else "DIFFERENT from results/campaign.json")
        sys.exit(not same)


if __name__ == "__main__":
    main()
