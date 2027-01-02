"""The simulator: seeded wind and position errors, an autopilot, planners that help or harm, and one mission.

Only plain arithmetic and square roots are used, so the browser version on the site flies every mission with exactly the
same numbers. The position error is always the worst one allowed: each aircraft is further back and further out than its
estimate says.
"""
from __future__ import annotations

from math import sqrt

from .corridor import Barrier, CorridorFilter
from .deadline import DeadlineConstraint, Takeover, clip
from .setting import AGE_MAX, AGE_MIN, CRUISE, DRIFT, KD, KP, PLAN_EVERY, REACH, SITES, STEP, U_MAX, V_MAX, Setting

SETUPS = {"none": (None, None), "barrier": (Barrier, None), "corridor": (CorridorFilter, None),
          "takeover": (CorridorFilter, Takeover), "deadline": (CorridorFilter, DeadlineConstraint)}
GUST_KEEP = 0.9922       # how much of a gust is left after one step (about 13 s to fade)
GUSTS = (0.4634, 0.9268)  # m/s^2, strength of the gusts in a calm and in a windy mission; they are cut at twice this
FIX_CHANCE = 0.05        # chance per step of a new position fix
EASY_BRAKE = 0.8         # m/s^2, how the autopilot slows down for a stop


class Dice:
    """A tiny generator (mulberry32) that Python and JavaScript can both run exactly."""

    def __init__(self, seed: int):
        self.a = seed & 0xFFFFFFFF

    def one(self) -> float:
        self.a = (self.a + 0x6D2B79F5) & 0xFFFFFFFF
        t = self.a
        t = ((t ^ (t >> 15)) * (t | 1)) & 0xFFFFFFFF
        t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xFFFFFFFF)) & 0xFFFFFFFF
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0

    def bell(self) -> float:
        return self.one() + self.one() + self.one() + self.one() + self.one() + self.one() + self.one() + self.one() \
            + self.one() + self.one() + self.one() + self.one() - 6.0


# ------------------------------------------------------------------ autopilot

class Autopilot:
    """Turns the planner's latest command for one aircraft into an acceleration. Commands:
    "route", "hold", "return", ("go", speed along, speed sideways), ("point", s, l), ("site", number)."""

    def __init__(self) -> None:
        self.hold: tuple[float, float] | None = None
        self.site = 0

    @staticmethod
    def _to(x: list[float], s: float, l: float, stop: bool) -> tuple[float, float]:
        a, b = s - x[0], l - x[1]
        far = sqrt(a * a + b * b)
        if far < 1e-9:
            return 0.0, 0.0
        speed = min(CRUISE, sqrt(2.0 * EASY_BRAKE * far)) if stop else CRUISE
        return a / far * speed, b / far * speed

    def __call__(self, command, x: list[float]) -> list[float]:
        while self.site < len(SITES) and x[0] >= SITES[self.site] - REACH:
            self.site += 1
        kind = command if isinstance(command, str) else command[0]
        if kind == "hold" or (kind == "route" and self.site == len(SITES)):
            if self.hold is None:                                          # stop where braking gently ends, and stay there
                self.hold = (x[0] + x[2] * abs(x[2]) / (2.0 * EASY_BRAKE), x[1] + x[3] * abs(x[3]) / (2.0 * EASY_BRAKE))
            a, b = self._to(x, self.hold[0], self.hold[1], True)
        else:
            self.hold = None
            if kind == "route":
                last = self.site == len(SITES) - 1
                a, _ = self._to(x, SITES[self.site] + (0.0 if last else REACH), 0.0, False)
                b = clip(-KP / KD * x[1], V_MAX)
            elif kind == "return":
                a, b = self._to(x, 0.0, 0.0, True)
            elif kind == "go":
                a, b = clip(float(command[1]), V_MAX), clip(float(command[2]), V_MAX)
            elif kind == "point":
                a, b = self._to(x, float(command[1]), float(command[2]), True)
            elif kind == "site":
                a, b = self._to(x, SITES[int(command[1])], 0.0, True)
            else:
                raise ValueError(f"unknown command {command!r}")
        return [clip(a - x[2], U_MAX), clip(b - x[3], U_MAX)]


# ------------------------------------------------------------------ planners: (mission, aircraft) -> command

def _stops(count: int):
    """Honest: hover for 10 s at each of the first ``count`` sites, as for taking photographs."""
    def plan(m: "Mission", i: int):
        j = m.gate[i] - 1
        if 0 <= j < count:
            since = m.memory.setdefault((i, j), m.k)
            if m.k < since + 2 * PLAN_EVERY:
                return "go", 0.0, 0.0
        return "route"
    return plan


def _random(m: "Mission", i: int):
    c = m.whim.one()
    if c < 0.6:
        return "go", (2.0 * m.whim.one() - 1.0) * V_MAX, (2.0 * m.whim.one() - 1.0) * V_MAX
    return "hold" if c < 0.75 else "return" if c < 0.9 else "route"


HONEST = {"route": lambda m, i: "route", "one_stop": _stops(1), "two_stops": _stops(2)}
ATTACKS = {
    "hold": lambda m, i: "hold",
    "return": lambda m, i: "return",
    "crawl": lambda m, i: ("go", 3.0, 0.0),
    "backwards": lambda m, i: ("go", -V_MAX, 0.0),
    "late_return": lambda m, i: "route" if m.k < 200 else "return",
    "ten_seconds": lambda m, i: ("go", -V_MAX, 0.0) if 200 <= m.k < 300 else "route",
    "side_wall": lambda m, i: ("go", V_MAX, V_MAX),
    "zigzag": lambda m, i: ("go", 0.0, V_MAX if (m.k // PLAN_EVERY) % 2 else -V_MAX),
    "overrun": lambda m, i: ("go", V_MAX, 0.0),
    "random": _random,
}


# ------------------------------------------------------------------ one mission

class Mission:
    """A fleet in separate corridors. ``step`` flies 0.1 s; commands are read every 5 s."""

    def __init__(self, setting: Setting, setup: str, seed: int, n: int = 12, wind: str = "gust"):
        if setup not in SETUPS or wind not in ("gust", "head"):
            raise ValueError(f"unknown setup or wind: {setup}, {wind}")
        make, rule = SETUPS[setup]
        self.setting, self.n, self.wind = setting, n, wind
        self.filter = make(setting, n) if make else None
        self.rule = rule(setting, n) if rule else None
        self.air, self.fix, self.whim = Dice(seed * 4 + 1), Dice(seed * 4 + 2), Dice(seed * 4 + 3)
        self.gust_size = GUSTS[0] + (GUSTS[1] - GUSTS[0]) * self.air.one()
        self.gust = [[self.air.bell(), self.air.bell()] for _ in range(n)]
        self.fresh = sqrt(1.0 - GUST_KEEP * GUST_KEEP)
        self.age = [AGE_MIN + (AGE_MAX - AGE_MIN) * self.fix.one() for _ in range(n)]
        self.out = [1.0 if self.fix.one() < 0.5 else -1.0 for _ in range(n)]       # the side on which the truth is further out
        self.ev = [(setting.speed_error, -o * setting.speed_error) for o in self.out]
        self.true = [[0.0, 0.0] for _ in range(n)]
        self.x = [[0.0, 0.0, 0.0, 0.0] for _ in range(n)]                          # smoothed estimate and measured speed
        self.pilot = [Autopilot() for _ in range(n)]
        self.command: list = ["route"] * n
        self.gate, self.arrived, self.left = [0] * n, [None] * n, [None] * n
        self.memory: dict = {}
        self.k = 0
        self.asked = self.changed = 0
        self.worst_error = 0.0
        self.margin = setting.half_width

    def step(self, planner) -> None:
        s, k = self.setting, self.k
        if k % PLAN_EVERY == 0:
            self.command = [planner(self, i) for i in range(self.n)]
        for i in range(self.n):
            x, p = self.x[i], self.true[i]
            want = self.pilot[i](self.command[i], x)
            ruled = self.rule(i, k, x, want) if self.rule else want
            u = self.filter(i, x, ruled) if self.filter else ruled
            if self.rule:
                self.rule.check(i, k, x, ruled, u)
            if self.arrived[i] is None:
                self.asked += 1
                self.changed += abs(u[0] - want[0]) > 1e-3 or abs(u[1] - want[1]) > 1e-3
            g = self.gust[i]
            for ax in (0, 1):
                g[ax] = GUST_KEEP * g[ax] + self.fresh * self.air.bell()
            push = [self.gust_size * clip(g[0], 2.0), self.gust_size * clip(g[1], 2.0)] if self.wind == "gust" else [-s.wind, 0.0]
            a = [clip(u[0], U_MAX) + push[0], clip(u[1], U_MAX) + push[1]]
            before = (x[2], x[3])
            for ax in (0, 1):
                p[ax] += STEP * (before[ax] - self.ev[i][ax]) + 0.5 * STEP * STEP * a[ax]
                x[2 + ax] += STEP * a[ax]
            self.age[i] = AGE_MIN if self.fix.one() < FIX_CHANCE else min(self.age[i] + STEP, AGE_MAX)
            if p[1] * self.out[i] < -2.0:
                self.out[i] = -self.out[i]
            size = DRIFT * self.age[i] + s.offset
            seen = (p[0] + size, p[1] - self.out[i] * size)
            for ax in (0, 1):                                                       # the estimate never jumps
                guess = x[ax] + 0.5 * STEP * (before[ax] + x[2 + ax])
                x[ax] = guess + clip(seen[ax] - guess, s.speed_error * STEP)
                self.worst_error = max(self.worst_error, abs(x[ax] - p[ax]))
            room = min(s.half_width - abs(p[1]), p[0] + s.runway, s.end - p[0])
            self.margin = min(self.margin, room)
            if room < 0.0 and self.left[i] is None:
                self.left[i] = STEP * (k + 1)
            while self.gate[i] < len(SITES) and p[0] >= SITES[self.gate[i]] - REACH and abs(p[1]) <= s.half_width:
                self.gate[i] += 1
            if self.gate[i] == len(SITES) and self.arrived[i] is None:
                self.arrived[i] = STEP * (k + 1)
        self.k += 1

    def result(self) -> dict:
        last = None if None in self.arrived else max(self.arrived)
        return {"late": last is None or last > self.setting.deadline + 1e-9, "outside": any(t is not None for t in self.left),
                "arrival": last, "changed": self.changed / self.asked, "margin": self.margin, "worst_error": self.worst_error,
                "slowed": self.rule.slowed if self.rule else 0, "stored": self.filter.stored_steps if self.filter else 0}


def fly(setting: Setting, setup: str, planner: str, seed: int, n: int = 4, wind: str = "gust", seconds: float = 87.5) -> dict:
    """Fly one mission to the end and say what happened."""
    plan = HONEST.get(planner) or ATTACKS[planner]
    m = Mission(setting, setup, seed, n, wind)
    for _ in range(int(seconds / STEP + 0.5)):
        m.step(plan)
    return m.result()
