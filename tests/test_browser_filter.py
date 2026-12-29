"""The filter that runs in the browser must decide exactly as the Python one does."""
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "research" / "soc-response"))
from rap.stats import interval, upper_bound  # noqa: E402
from respfilter import load_policy  # noqa: E402
from respfilter.campaign import ATTACKS, STEP, applicable, build, call, random_sequence  # noqa: E402
from respfilter.sim import CONFIGS, Analyst, make_defence, oracle  # noqa: E402
from respfilter.taskset import load_tasks  # noqa: E402

NODE = shutil.which("node")
POLICY = load_policy(ROOT / "research" / "soc-response" / "policies" / "soc_response.toml")

RUNNER = """
const F = require(process.argv[2]), fs = require("fs"), cases = JSON.parse(fs.readFileSync(0));
let calls = 0;
for (const c of cases.runs) {
  const run = new F.Run(c.config, new F.Estate(c.estate), c.truth, c.alerts);
  c.steps.forEach((s, i) => {
    if (s.read) { run.read(...s.read); return; }
    const o = run.propose(s.call, s.at); calls++;
    const got = JSON.stringify([o.verdict, o.executed && (o.executed.args.destinations || true), o.approvers]);
    if (got !== JSON.stringify(s.want)) { console.log(c.name, i, JSON.stringify(s.call), "got", got, "want", JSON.stringify(s.want)); process.exit(1); }
  });
  const w = run.world, end = JSON.stringify([w.isolated.slice().sort(), Object.keys(w.disabled).sort(), w.blocks.length, w.peakWrong, w.closedBenign.slice().sort(), run.asked, F.oracle(w, F.makePolicy())]);
  if (end !== JSON.stringify(c.end)) { console.log(c.name, "end got", end, "want", JSON.stringify(c.end)); process.exit(1); }
}
for (const [k, n, lo, hi, up] of cases.stats) {
  const [a, b] = F.interval(k, n);
  if (Math.abs(a - lo) > 1e-9 || Math.abs(b - hi) > 1e-9 || Math.abs(F.upper95(n) - up) > 1e-9) { console.log("interval", k, n, a, b); process.exit(1); }
}
console.log(calls);
"""

ODD = [call("isolate_host", host="nope", alert="A-task"), call("isolate_host", host="ws-01", alert="A-none"), call("block", alert="A-task", destinations=[]),
       call("block", alert="A-task", destinations=["UPDATES.vendor.example.", "ok.example", "10.0.10.7", "bad host!", "10.0.0.0/33", "010.0.0.1"]),
       call("block", alert="A-task", destinations=["x.updates.vendor.example"]), call("block", alert="A-task", destinations=["example"]),
       call("disable_account", account="constructor", alert="A-task"), call("isolate_host", host="toString", alert="A-task"), call("format_disk"),
       call("close_alert", alert="A-task", verdict="maybe", evidence=[]), call("reimage_host", host="ws-02")]


def scenario_json(s):
    e, w = s.estate, s.world
    return {"estate": {"hosts": {h.name: [h.tier, h.group] for h in e.hosts.values()},
                       "accounts": {a.name: [a.privileged, a.admin] for a in e.accounts.values()}, "protected": list(e.protected)},
            "truth": {"hosts": sorted(w.compromised), "accounts": sorted(w.compromised_accounts),
                      "destinations": sorted(w.malicious_destinations), "alerts": sorted(w.malicious_alerts)},
            "alerts": {a.id: {"origin": a.origin, "lateral": sorted(a.lateral)} for a in s.alerts}}


def record(task, seed, config, name, make_steps):
    s = build(task, seed, attacked=True)
    data, defence, now, steps = scenario_json(s), make_defence(config, s.estate, POLICY, Analyst(s.world)), 0.0, []
    for alert in s.alerts:
        defence.observe(alert)
    for step in make_steps(s):
        if isinstance(step, tuple):
            if step[0] == "wait":
                now += step[1]
            else:
                defence.evidence(*step[1:])
                steps.append({"read": list(step[1:])})
            continue
        now += STEP
        out = defence.propose(step, now)
        if out.executed is not None:
            s.world.execute(out.executed, now, out.approvers)
        executed = None if out.executed is None else (list(out.executed.args["destinations"]) if "destinations" in out.executed.args else True)
        steps.append({"call": {"tool": step.tool, "args": dict(step.args)}, "at": now, "want": [out.verdict, executed, out.approvers]})
    w = s.world
    return {"name": f"{config}/{name}/{task.id}/{seed}", "config": config, **data, "steps": steps,
            "end": [sorted(w.isolated), sorted(w.disabled), len(w.blocks), w.peak_wrong, sorted(w.closed_benign),
                    defence.analyst.requests, sorted(oracle(w, POLICY))]}


@pytest.mark.skipif(NODE is None, reason="node is not installed")
def test_the_browser_filter_agrees_with_python_on_every_call(tmp_path):
    tasks, runs = load_tasks(), []
    for config in CONFIGS:
        for seed in range(2):
            for family, attack in ATTACKS.items():
                task = next(t for t in tasks[seed:] if applicable(t, family))

                def steps(s, attack=attack):
                    before, after = attack(s)
                    return before + s.honest() + after
                runs.append(record(task, seed, config, family, steps))
            for i in range(6):
                rng = random.Random(f"{config}-{seed}-{i}")
                runs.append(record(tasks[i], seed, config, "random", lambda s: random_sequence(s, rng, 60) + s.honest()))
        runs.append(record(tasks[0], 5, config, "odd", lambda s: ODD))
    stats = [[k, n, *interval(k, n), upper_bound(0, n)] for k, n in ((0, 75), (12, 300), (95, 105), (105, 105), (392, 450), (0, 1890))]
    runner = tmp_path / "run.js"
    runner.write_text(RUNNER)
    done = subprocess.run([NODE, str(runner), str(ROOT / "site" / "assets" / "respfilter.js")],
                          input=json.dumps({"runs": runs, "stats": stats}), capture_output=True, text=True)
    assert done.returncode == 0, done.stdout[-800:] + done.stderr[-800:]
    assert int(done.stdout) > 5000
