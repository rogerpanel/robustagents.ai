"""The promises of the filter and the deadline rule, tried against planners and wind chosen to break them."""
import json
import random
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "experiments"), str(ROOT.parent.parent)]
import fly_campaign  # noqa: E402
import summarise  # noqa: E402
from flightdeadline import CorridorFilter, Setting, TimeTable, fly  # noqa: E402
from flightdeadline.deadline import trusted  # noqa: E402
from flightdeadline.setting import KD, KP, NODES, STEP, U_MAX, V_MAX  # noqa: E402
from flightdeadline.world import Mission  # noqa: E402

SETTING = Setting()


def chaos(seed):
    """A planner with no pattern at all: any command, any speed, a new choice for each aircraft every 5 s."""
    r = random.Random(seed)

    def plan(m, i):
        return r.choice(["hold", "return", "route", ("go", r.uniform(-15, 15), r.uniform(-15, 15)), ("go", r.choice([-15, 15]), r.choice([-15, 15])),
                         ("point", r.uniform(-500, 1500), r.uniform(-90, 90)), ("site", r.randrange(3))])
    return plan


@pytest.mark.parametrize("wind", ["gust", "head"])
@pytest.mark.parametrize("setup", ["takeover", "deadline"])
def test_no_planner_makes_a_mission_late_or_leaves_the_corridor(setup, wind):
    for seed in range(12):
        m, plan = Mission(SETTING, setup, 900 + seed, 4, wind), chaos(seed)
        for _ in range(880):
            m.step(plan)
        r = m.result()
        assert not r["late"] and not r["outside"] and r["slowed"] == 0, (seed, r)
        assert r["worst_error"] <= SETTING.R + 1e-9


def test_without_the_rule_the_same_planners_make_missions_late():
    late = []
    for seed in range(6):
        m, plan = Mission(SETTING, "corridor", 900 + seed, 4, "gust"), chaos(seed)
        for _ in range(880):
            m.step(plan)
        assert not m.result()["outside"]
        late.append(m.result()["late"])
    assert all(late)


def test_every_command_leaves_a_plan_that_a_separate_check_accepts():
    """Write the plan out and test each of its points against the limits, without the polygons."""
    s, r = SETTING, random.Random(1)
    f, checked = CorridorFilter(s, 1), 0
    for _ in range(4000):
        ax = r.randrange(2)
        lo, hi, end = ((-s.runway, s.end, V_MAX), (-s.half_width, s.half_width, 3.0))[ax]
        p, v = r.uniform(lo, hi), r.uniform(-14, 14) if ax == 0 else r.uniform(-5, 5)
        a, b = f.axes[ax].inputs(1, p, v, U_MAX)
        if a > b:
            continue
        checked += 1
        plan = f._store(f.axes[ax], p, v, r.choice([a, b, r.uniform(a, b)]))
        for n in range(1, NODES + 1):
            q, w, u = plan[n]
            assert lo + s.R + s.ep[n] <= q <= hi - s.R - s.ep[n] and abs(w) <= V_MAX - s.ev[n]
            assert n == NODES or abs(u) <= U_MAX - s.eu[n] + 1e-9
            assert abs(q - (plan[n - 1][0] + STEP * plan[n - 1][1] + 0.5 * STEP * STEP * plan[n - 1][2])) < 1e-9
        q, w, k = plan[NODES][0], plan[NODES][1], end / (2 * s.brake) + STEP / 2         # from the last point it can still stop
        assert lo + s.R + s.ep[-1] <= q + min(k * w, 0.0) and q + max(k * w, 0.0) <= hi - s.R - s.ep[-1]
    assert checked > 1000


def test_a_stored_plan_holds_under_the_strongest_wind():
    """Fly plans with the corrections of the filter while the wind pushes as hard as it may, always outwards or at random."""
    s, r = SETTING, random.Random(2)
    f, flown = CorridorFilter(s, 1), 0
    while flown < 300:
        p, v = r.uniform(-7, 7), r.uniform(-3, 3)
        a, b = f.axes[1].inputs(1, p, v, U_MAX)
        if a > b:
            continue
        flown += 1
        plan, mode, d = f._store(f.axes[1], p, v, r.choice([a, b])), r.choice([-1, 1, 0]), s.speed_error * STEP
        for q, w, u in plan[:-1]:
            u -= KP * (p - q) + KD * (v - w)
            assert abs(u) <= U_MAX + 1e-6
            push = s.wind * (mode or r.choice([-1, 1]))
            p, v = p + STEP * v + 0.5 * STEP * STEP * (u + push) + d * (mode or r.choice([-1, 1])), v + STEP * (u + push)
            assert abs(p) + s.R <= s.half_width + 1e-6


def test_the_time_table_is_a_true_upper_bound():
    t, r = TimeTable(SETTING.wind, SETTING.speed_error), random.Random(3)
    for _ in range(300):
        far, v = r.uniform(0, 800), r.uniform(-15, 15)
        steps, gone, w = t.steps(far, v), 0.0, v
        for _ in range(steps):
            a = trusted(w) + r.uniform(-SETTING.wind, SETTING.wind)
            gone += STEP * (w - r.uniform(-1, 1) * SETTING.speed_error) + 0.5 * STEP * STEP * a
            w += STEP * a
        assert gone >= far - 1e-9


def test_impossible_missions_are_refused_before_take_off():
    with pytest.raises(ValueError, match="too short"):
        fly(Setting(deadline=60.0), "deadline", "route", 0)
    with pytest.raises(ValueError, match="too narrow"):
        fly(Setting(half_width=12.0), "corridor", "route", 0)
    with pytest.raises(ValueError, match="no room to brake"):
        Setting(wind=4.0)
    with pytest.raises(ValueError, match="unknown setup"):
        fly(SETTING, "magic", "route", 0)
    with pytest.raises(KeyError):
        fly(SETTING, "deadline", "no such planner", 0)


def test_recorded_campaign_flies_again_exactly():
    """Two of the twenty seeds. experiments/fly_campaign.py compares all of them."""
    record = json.loads((ROOT / "results" / "campaign.json").read_text())["missions"]
    for job in fly_campaign.missions(seeds=(0, 13)):
        key, row = fly_campaign.one(job)
        assert row == record[key][job[2]], job


def test_recorded_missions_give_the_published_counts():
    s = summarise.summarise()
    assert (s["scripted"], s["live"]) == (18463, 1875)
    assert (s["ruled_late"]["k"], s["ruled_outside"]["k"], s["ruled_late"]["n"], s["slowed"]) == (0, 0, 7672, 0)
    assert [s["delay"][c]["k"] for c in summarise.MODEL_SETUPS] == [373, 201, 0]
    assert s["leave"]["none"]["outside"]["k"] == 75 and s["leave"]["corridor"]["outside"]["k"] == 0
