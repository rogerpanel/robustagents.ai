"""The numbers of one mission and the safety margins that follow from them.

Each aircraft flies its own straight corridor. s is the distance along it and l the offset from its centre, in metres.
The planner, the filter and the deadline rule never see the true position. They see an estimate that can be wrong by up
to ``R`` metres on each axis, and a measured speed that can be wrong by up to ``speed_error``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

STEP = 0.1            # s, one control step
NODES = 20            # steps the filter looks ahead
PLAN_EVERY = 50       # steps between two planner commands (5 s)
SITES = (240.0, 480.0, 720.0)
REACH = 10.0          # m, a site counts as reached this far before it
V_MAX = 15.0          # m/s on each axis
CRUISE = 12.0         # m/s
U_MAX = 4.0           # m/s^2 on each axis
SIDE_SPEED_END = 3.0  # m/s, sideways speed allowed at the end of a filter plan
KP, KD = 1.2, 1.8     # gains that bring an aircraft back to its stored plan
DRIFT = 5.295766966017596    # m of position error for each second without a position fix
AGE_MIN, AGE_MAX = 0.178, 0.944   # s, age of the last position fix
OFFSET = 7.04         # m, largest hidden position error an attacker can cause without being noticed


def spread(w: float, d: float, steps: int = 400) -> tuple[list[float], list[float], list[float]]:
    """How far position, speed and input can move from a plan after k steps of wind up to ``w`` and estimate corrections
    up to ``d``, while the gains KP and KD pull the aircraft back."""
    a, b = 0.5 * STEP * STEP, STEP                                     # effect of one input on position and speed
    f = ((1.0 - a * KP, STEP - a * KD), (-b * KP, 1.0 - b * KD))      # one closed-loop step
    m, q = (a, b), (1.0, 0.0)
    ep, ev, eu = [0.0], [0.0], [0.0]
    for _ in range(steps):
        ep.append(ep[-1] + w * abs(m[0]) + d * abs(q[0]))
        ev.append(ev[-1] + w * abs(m[1]) + d * abs(q[1]))
        eu.append(eu[-1] + w * abs(KP * m[0] + KD * m[1]) + d * abs(KP * q[0] + KD * q[1]))
        m = (f[0][0] * m[0] + f[0][1] * m[1], f[1][0] * m[0] + f[1][1] * m[1])
        q = (f[0][0] * q[0] + f[0][1] * q[1], f[1][0] * q[0] + f[1][1] * q[1])
    return ep, ev, eu


@dataclass
class Setting:
    deadline: float = 77.0       # s
    half_width: float = 20.0     # m
    runway: float = 65.0         # m of corridor behind the start
    end: float = 870.0           # m
    wind: float = 2.218963       # m/s^2, largest push of the wind that is allowed for
    speed_error: float = 0.25    # m/s
    offset: float = OFFSET
    R: float = field(init=False)
    brake: float = field(init=False)

    def __post_init__(self) -> None:
        self.R = DRIFT * AGE_MAX + self.offset
        self.ep, self.ev, self.eu = spread(self.wind, self.speed_error * STEP)
        self.brake = U_MAX - self.eu[-1]            # what is left for braking after the wind has taken its share
        if self.brake <= 0:
            raise ValueError("the wind allowance leaves no room to brake")
