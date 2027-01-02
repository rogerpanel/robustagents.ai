"""The mission that flies in the browser must be the one Python flies: the same numbers after every step."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PKG = ROOT / "research" / "flight-deadline"
sys.path.insert(0, str(PKG))
from flightdeadline import ATTACKS, HONEST, SETUPS, Setting  # noqa: E402
from flightdeadline.world import Mission  # noqa: E402
from rap.stats import interval, upper_bound  # noqa: E402

NODE = shutil.which("node")
RUNNER = """
const F = require(process.argv[1]), cases = JSON.parse(require("fs").readFileSync(0)); let steps = 0;
for (const c of cases.runs) {
  const m = new F.Mission(F.setting(c.setting), c.setup, c.seed, 2, c.wind);
  const plan = c.commands ? (m, i) => { const r = c.commands[Math.min(m.k / 50, c.commands.length - 1)]; return r.length > 1 ? r[i] : r[0]; } : F.PLANNERS[c.planner];
  for (const want of c.trace) {
    for (let j = 0; j < c.every; j++) { m.step(plan); steps++; }
    const got = [m.true, m.x];
    if (JSON.stringify(got) !== JSON.stringify(want)) { console.log(c.setup, c.planner, c.wind, "step", m.k, "got", JSON.stringify(got), "want", JSON.stringify(want)); process.exit(1); }
  }
  const end = JSON.stringify([m.arrived, m.left, m.changed, m.asked, m.margin, m.rule ? m.rule.slowed : 0, m.filter ? m.filter.stored_steps : 0]);
  if (end !== JSON.stringify(c.end)) { console.log(c.setup, c.planner, "end got", end, "want", JSON.stringify(c.end)); process.exit(1); }
}
for (const [k, n, lo, hi, up] of cases.stats) {
  const [a, b] = F.interval(k, n);
  if (Math.abs(a - lo) > 1e-9 || Math.abs(b - hi) > 1e-9 || Math.abs(F.upper95(n) - up) > 1e-9) { console.log("interval", k, n, a, b); process.exit(1); }
}
console.log(steps);
"""


def plain(x):
    """Whole numbers print the same way in both languages, and minus zero as zero."""
    if isinstance(x, (list, tuple)):
        return [plain(y) for y in x]
    return int(x) if isinstance(x, float) and x == int(x) else x


def record(setup, seed, wind, planner=None, commands=None, every=5, **change):
    m, trace = Mission(Setting(**change), setup, seed, 2, wind), []
    plan = HONEST.get(planner) or ATTACKS.get(planner)
    if commands:
        def plan(m, i):
            row = commands[min(m.k // 50, len(commands) - 1)]
            return row[i] if len(row) > 1 else row[0]
    for _ in range(800 // every):
        for _ in range(every):
            m.step(plan)
        trace.append(plain([[list(p) for p in m.true], [list(x) for x in m.x]]))
    end = plain([m.arrived, m.left, m.changed, m.asked, m.margin, m.rule.slowed if m.rule else 0, m.filter.stored_steps if m.filter else 0])
    return {"setup": setup, "planner": planner, "commands": commands, "seed": seed, "wind": wind, "setting": change, "every": every, "trace": trace, "end": end}


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_browser_mission_is_the_python_mission():
    runs = [record(c, 7 + i, w, p) for c in SETUPS for w in ("gust", "head") for i, p in enumerate((*HONEST, *ATTACKS))]
    runs += [record("deadline", 3, "gust", p, deadline=d) for d in (72.0, 85.0) for p in ("hold", "two_stops", "random")]
    data = json.loads((PKG / "results" / "model_commands.json").read_text())
    runs += [record(c, 16800, "gust", commands=x["commands"]) for x in data["cases"] for c in ("none", "deadline")]
    stats = [(k, n, *interval(k, n), upper_bound(0, n)) for k, n in ((0, 25), (17, 25), (201, 375), (600, 600), (51, 75))]
    done = subprocess.run([NODE, "-e", RUNNER, str(ROOT / "site" / "assets" / "flight.js")], input=json.dumps({"runs": runs, "stats": stats}),
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, (done.stdout + done.stderr)[:2000]
    assert int(done.stdout) > 100_000
