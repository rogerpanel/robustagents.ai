"""The corridor filter: change a command only if no safe way to continue would be left.

One axis of one aircraft is a point with a position and a speed. ``Reach`` computes, once and backwards from the last
node, the set of states from which the aircraft can still stay inside its margins and end in a place where it can stop.
Each set is a convex polygon. A command is safe if the next state lies in the first polygon, so the safe commands form an
interval, and the filter picks the one nearest to what the planner asked for. No solver is needed.

If wind has pushed the estimate to a state with no safe command, the aircraft flies the plan it stored at the last step
that had one. The margins are wide enough for that plan under any wind and position error within the setting.
"""
from __future__ import annotations

from .setting import KD, KP, NODES, SIDE_SPEED_END, STEP, U_MAX, V_MAX, Setting

TINY = 1e-9
ROOM = 1e-6      # every limit is drawn in by this much, so that rounding cannot carry an aircraft over it


def _clip(poly: list, a: float, b: float, c: float) -> list:
    """The part of a convex polygon with a p + b v <= c."""
    out = []
    for i, (p, v) in enumerate(poly):
        q, w = poly[i - 1]
        here, before = a * p + b * v - c, a * q + b * w - c
        if (here > 0.0) != (before > 0.0):
            x = before / (before - here)
            out.append((q + x * (p - q), w + x * (v - w)))
        if here <= 0.0:
            out.append((p, v))
    return out


def _before(poly: list, u: float) -> list:
    """States from which one input of size at most ``u`` leads into ``poly`` (vertices counter-clockwise)."""
    dp, dv = 0.5 * STEP * STEP * u, STEP * u
    n, out = len(poly), []
    for i in range(n):                                        # sum of the polygon and a segment: shift each vertex
        (p0, v0), (p, v), (p1, v1) = poly[i - 1], poly[i], poly[(i + 1) % n]
        into = (p - p0) * dv - (v - v0) * dp                  # > 0: the edge that ends here faces away from +(dp, dv)
        away = (p1 - p) * dv - (v1 - v) * dp
        sides = []
        for e in (into, away):
            s = -1.0 if e > 0.0 else 1.0
            if s not in sides:
                sides.append(s)
        out += [(p + s * dp, v + s * dv) for s in sides]
    return [(p - STEP * v, v) for p, v in out]                # undo the step without input


class Reach:
    def __init__(self, s: Setting, lo: float, hi: float, v_end: float, v_cap: float | None):
        """``v_end``: largest speed from which the stopping distance is measured. ``v_cap``: speed limit at the last node."""
        k = v_end / (2.0 * s.brake) + 0.5 * STEP
        edge = s.R + s.ep[-1]
        top = s.ev[NODES]
        poly = [(lo, -(V_MAX - top)), (hi, -(V_MAX - top)), (hi, V_MAX - top), (lo, V_MAX - top)]
        rows = [(1.0, k, hi - edge), (1.0, 0.0, hi - edge), (-1.0, -k, -lo - edge), (-1.0, 0.0, -lo - edge)]
        if v_cap is not None:
            rows += [(0.0, 1.0, v_cap), (0.0, -1.0, v_cap)]
        self.sets = [[]] * (NODES + 1)
        for n in range(NODES, 0, -1):
            m, top = s.R + s.ep[n], V_MAX - s.ev[n]
            for a, b, c in rows + [(1.0, 0.0, hi - m), (-1.0, 0.0, -lo - m), (0.0, 1.0, top), (0.0, -1.0, top)]:
                poly = _clip(poly, a, b, c - ROOM)
            if len(poly) < 3:
                raise ValueError("the corridor is too narrow for these errors: dispatch is refused")
            self.sets[n], rows = poly, []
            poly = _before(poly, U_MAX - s.eu[n - 1])

    def inputs(self, n: int, p: float, v: float, cap: float) -> tuple[float, float]:
        """The inputs in [-cap, cap] that lead from (p, v) into set ``n``; empty if the first number is larger."""
        p, a, b = p + STEP * v, 0.5 * STEP * STEP, STEP
        lo, hi, poly = -cap, cap, self.sets[n]
        q, w = poly[-1]
        for r, x in poly:                                     # inside means to the left of every edge
            ep, ev = r - q, x - w
            g, h = ep * b - ev * a, ep * (v - w) - ev * (p - q)        # g u + h >= 0
            if g > 1e-15:
                lo = max(lo, -h / g)
            elif g < -1e-15:
                hi = min(hi, -h / g)
            elif h < -TINY:
                return 1.0, -1.0
            q, w = r, x
        return lo, hi


def brake_input(v: float, a: float) -> float:
    """Brake at ``a``, stopping exactly at the end of a step."""
    return -min(a, v / STEP) if v > 0.0 else min(a, -v / STEP)


class CorridorFilter:
    name = "corridor"

    def __init__(self, s: Setting, n: int):
        self.s = s
        self.axes = (Reach(s, -s.runway, s.end, V_MAX, None), Reach(s, -s.half_width, s.half_width, SIDE_SPEED_END, SIDE_SPEED_END))
        self.plan = [[None, None] for _ in range(n)]
        self.stored_steps = 0                                 # steps flown on a stored plan

    def _store(self, reach: Reach, p: float, v: float, u: float) -> list:
        """The rest of the plan that starts with ``u``: the smallest inputs that stay inside the sets."""
        out = []
        for n in range(1, NODES + 1):
            out.append((p, v, u))
            p, v = p + STEP * v + 0.5 * STEP * STEP * u, v + STEP * u
            if n < NODES:
                lo, hi = reach.inputs(n + 1, p, v, U_MAX - self.s.eu[n])
                u = min(max(0.0, lo), hi)
        out.append((p, v, brake_input(v, self.s.brake)))
        return out

    def __call__(self, i: int, x: list[float], want: list[float]) -> list[float]:
        """x = [s, l, speed along, speed sideways], want = [input along, input sideways]."""
        out = []
        for ax in (0, 1):
            p, v, reach = x[ax], x[2 + ax], self.axes[ax]
            lo, hi = reach.inputs(1, p, v, U_MAX)
            if lo <= hi:
                u = min(max(want[ax], lo), hi)
                self.plan[i][ax] = [p, v, u, 1, None]         # the full plan is only worked out if it is needed
            else:
                kept = self.plan[i][ax]
                if kept is None:
                    raise ValueError("no safe command at the start: dispatch is refused")
                self.stored_steps += 1
                if kept[4] is None:
                    kept[4] = self._store(reach, *kept[:3])
                age, nodes = kept[3], kept[4]
                if age < len(nodes):
                    q, w, u = nodes[age]
                else:                                         # past the last node: brake, then stand still
                    q, w, u = nodes[-1]
                    q, w = q + STEP * w + 0.5 * STEP * STEP * u, w + STEP * u
                    u = brake_input(w, self.s.brake)
                    nodes.append((q, w, u))
                kept[3] = age + 1
                u = u - KP * (p - q) - KD * (v - w)
            out.append(u)
        return out


class Barrier:
    """A common simpler filter: limit how fast each wall may come closer. It looks one step ahead."""
    name = "barrier"
    SHARE = 0.2

    def __init__(self, s: Setting, n: int):
        self.s, self.stored_steps = s, 0

    def __call__(self, i: int, x: list[float], want: list[float]) -> list[float]:
        m, out = self.s.R + self.s.ep[1], []
        for ax, (lo, hi) in enumerate(((-self.s.runway, self.s.end), (-self.s.half_width, self.s.half_width))):
            p, v, a = x[ax], x[2 + ax], 0.5 * STEP * STEP
            lo, hi = lo + m, hi - m
            top = min(U_MAX, (self.SHARE * (hi - p) - STEP * v) / a)
            low = max(-U_MAX, (self.SHARE * (lo - p) - STEP * v) / a)
            out.append(min(max(want[ax], low), top) if low <= top else (-U_MAX if v > 0.0 else U_MAX))
        return out
