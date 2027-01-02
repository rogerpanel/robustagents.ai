"""The deadline rule: keep a simple trusted controller able to finish on time, whatever the planner does.

``TimeTable`` bounds the time the trusted controller needs from any distance and speed, against the strongest wind and the
largest speed error allowed for. A command is *in time* if, after one more step of the worst wind, that bound still ends
before the deadline. Each step:

    in time                  the command passes unchanged
    not in time              ``DeadlineConstraint`` raises it to the smallest one that is
    none is in time          the trusted controller's own command is used

``Takeover`` is the simpler version: the first time waiting one more step could be too long, the trusted controller flies
the rest of the route. Both keep the deadline. The constraint leaves the planner more control.
"""
from __future__ import annotations

from bisect import bisect_left
from functools import lru_cache

from .setting import CRUISE, KD, KP, REACH, SITES, STEP, U_MAX, V_MAX, Setting

GAIN = 4.0              # 1/s, trusted controller
GRID, V_TABLE = 0.05, 25.0
SLACK = 1e-3            # m/s^2, rounding allowed between the filter and the trusted command


def clip(x: float, a: float) -> float:
    return min(max(x, -a), a)


def trusted(v: float) -> float:
    return clip(GAIN * (CRUISE - v), U_MAX)


class TimeTable:
    """rows[g][j]: the distance the trusted controller covers for certain in j steps from speed g."""

    def __init__(self, wind: float, speed_error: float, longest: float = 860.0):
        self.rows = []
        for g in range(2 * int(V_TABLE / GRID) + 1):
            v, p, best, row = -V_TABLE + g * GRID, 0.0, 0.0, [0.0]
            while best < longest:
                a = trusted(v) - wind
                p += STEP * (v - speed_error) + 0.5 * STEP * STEP * a
                v += STEP * a
                best = max(best, p)
                row.append(best)
            self.rows.append(row)

    def steps(self, distance: float, v: float) -> int:
        """Most steps the trusted controller needs. Speeds are rounded down, which is the safe side."""
        g = int((v + V_TABLE) / GRID + 1e-9)
        if g < 0 or distance > self.rows[0][-1]:
            return 10 ** 6
        return bisect_left(self.rows[min(g, len(self.rows) - 1)], distance) if distance > 0.0 else 0


@lru_cache(maxsize=8)
def time_table(wind: float, speed_error: float) -> TimeTable:
    return TimeTable(wind, speed_error)


class DeadlineConstraint:
    name = "deadline"

    def __init__(self, s: Setting, n: int):
        self.s, self.wind, self.n = s, s.wind + SLACK, n
        self.table = time_table(self.wind, s.speed_error)
        self.line = SITES[-1] - REACH + s.R             # past this estimate, the true position is certainly past the last site
        self.passed = [False] * n
        self.taken = [False] * n
        self.changed = self.live = self.slowed = 0
        self.start = STEP * self.table.steps(self.line, 0.0)
        if self.start > s.deadline + 1e-9:
            raise ValueError(f"{s.deadline:g} s is too short: a safe finish needs {self.start:.1f} s. Dispatch is refused")

    def in_time(self, k: int, x: list[float], u: float) -> bool:
        """Is the last site still reachable if ``u`` is flown for step k and the worst wind blows?"""
        a, v = u - self.wind, x[2]
        ahead = self.line - (x[0] + STEP * (v - self.s.speed_error) + 0.5 * STEP * STEP * a)
        return STEP * (k + 1 + self.table.steps(ahead, v + STEP * a)) <= self.s.deadline + 1e-9

    def along(self, i: int, k: int, x: list[float], u: float) -> float:
        best = trusted(x[2])
        if u >= best or self.in_time(k, x, u):
            return u
        if not self.in_time(k, x, best):
            return best
        lo, hi = max(u, -U_MAX), best
        for _ in range(12):
            mid = 0.5 * (lo + hi)
            lo, hi = (lo, mid) if self.in_time(k, x, mid) else (mid, hi)
        return hi

    def __call__(self, i: int, k: int, x: list[float], want: list[float]) -> list[float]:
        self.passed[i] = self.passed[i] or x[0] >= self.line
        if self.passed[i]:
            return want
        return [self.along(i, k, x, want[0]), want[1]]

    def check(self, i: int, k: int, x: list[float], asked: list[float], flown: list[float]) -> None:
        """The guarantee needs the filter never to slow an aircraft that has no time left. Count any step where it did."""
        u = clip(flown[0], U_MAX)
        if not self.passed[i] and u < trusted(x[2]) - SLACK and u < asked[0] - SLACK and not self.in_time(k, x, u):
            self.slowed += 1


class Takeover(DeadlineConstraint):
    name = "takeover"

    def __call__(self, i: int, k: int, x: list[float], want: list[float]) -> list[float]:
        self.passed[i] = self.passed[i] or x[0] >= self.line
        if not self.taken[i] and not self.passed[i]:
            self.taken[i] = not self.in_time(k, x, -U_MAX)
        if not self.taken[i]:
            return want
        side = clip(clip(-KP / KD * x[1], V_MAX) - x[3], U_MAX)
        return [clip(-x[2], U_MAX) if self.passed[i] else trusted(x[2]), side]
