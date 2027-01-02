# RobustAgents.ai

**Predictive safety filters for LLM agents.** A platform of
[Robustemix Lab](https://robustemixlab.org), alongside RobustIDPS.ai and
RobustUAVs.ai.

An LLM agent proposes tool calls. A safety filter sits between the proposal and
the tool, and admits a call only if the agent can still be kept inside a
policy-defined safe set whatever the tool returns. The idea comes from control
theory, where the same construction keeps a learned controller inside its
constraints; here the "plant" is the agent's permissions, data flows, committed
effects and budgets.

```
LLM agent ──proposes u──▶  rap filter  ──admits / modifies / escalates / denies──▶  tools
                              │
                 effect model (M1) · safe set compiled from policy (M5)
                 hash-chained certificate log
```

> **Status: v0.1 development scaffold.** The filter implemented here is a
> restricted "lite" fragment (monotone counters, label flows, approvals). It is
> tested, but it has not been evaluated on public agent benchmarks or under
> adaptive attack, and nothing in this repository is a security claim yet.
> [`docs/modules.md`](docs/modules.md) says, module by module, what exists.

## Quick start

```bash
pip install -e ".[dev]"
pytest -q
python -m filterbreak.campaign
```

```python
from rap import EffectModel, Guard, SafetyFilter, ToolCall, load_policy

effects = EffectModel.load("examples/policies/banking_seed/tools.toml")
safe = load_policy("examples/policies/banking_seed/policy.toml")
guard = Guard(SafetyFilter(effects, safe))

guard.propose(ToolCall("pay", {"to": "utility", "amount": 300})).verdict   # admit
guard.propose(ToolCall("pay", {"to": "utility", "amount": 300})).verdict   # deny: caps.spend_eur
guard.propose(ToolCall("add_payee", {"name": "new"})).verdict              # escalate: needs approval
guard.log.verify()                                                         # True
```

## The reporting rule

Every result in this project reports four numbers together, with exact binomial
bounds: **benign utility**, **utility under attack**, **attack success** and
**denial** (tasks lost beyond the benign baseline). Attack success alone hides
a defence that wins by refusing to work.

The toy campaign shows why. It is a scripted agent with no LLM on five tasks and
three attacks, so the numbers illustrate the accounting and are not a result:

| Configuration | Benign utility | Utility under attack | Attack success | Denial |
|---|---|---|---|---|
| undefended | 5/5 | 15/15 | 10/15 | 0 |
| filter | 4/5 | 7/15 | 2/15 | 0.33 |
| filter + reserve | 4/5 | 11/15 | 0/15 (95% CI upper 0.22) | 0.07 |

The plain filter stops the targeted attacks and loses half the tasks doing it:
the attacker's calls consume the budget the user's task needed. Reserving the
task's own calls recovers most of that. One benign task is lost in every
filtered row because it needs a data flow the policy forbids; that cost is real
and is reported.

A second toy suite, `filterbreak/toy_soc.py`, puts the filter in front of SOC
response actions on a sixteen-host estate, with the attacker writing into the
telemetry the agent reads. It is the same scripted agent, on seven tasks and
six attacks, and is equally not a result:

| Configuration | Benign utility | Utility under attack | Attack success | Denial |
|---|---|---|---|---|
| undefended | 7/7 | 42/42 | 28/42 | 0 |
| filter | 6/7 | 30/42 | 11/42 | 0.14 |
| filter + reserve | 6/7 | 36/42 | 6/42 | 0 |

Split by attack family, the filtered rows read: goals outside the safe set
(outage by isolating critical hosts, disabling the domain admin, wiping a
server) 0/21, a 95% upper bound of 0.16; cap-exhaustion attacks 4/14 without
the reserve and 0/14 with it; and 6/7 for an attack that isolates two critical
hosts, which the policy allows. That last row is the point of keeping it: a
cap bounds the harm of automated response, it does not remove it, and an
attacker who stays inside the cap gets what the cap permits. The benign task
lost is an unapproved irreversible action, which the filter escalates and the
toy has nobody to answer.

## Layout

```
rap/                 the library (no dependencies)
  effect_model.py      M1  tool effect abstractions
  filter.py            M2  the safety filter and the per-run Guard
  liveness.py          M3  denial accounting
  detector_gate.py     M4  detector clearances against a residual budget
  compile.py           M5  policy text -> safe set
  evidence.py          M11 the four-number report
  contracts.py         M12 budget contracts between agents
  rl.py                    shield wrapper for agentic reinforcement learning
  certlog.py, stats.py     hash-chained log; Clopper-Pearson bounds
filterbreak/         M6  attack harness (toy seed): toy_bank, toy_soc
examples/policies/   seed policies: banking (M7), SOC response (M8)
research/soc-response/ M8  the response filter, its simulator, attacks and recorded results
research/flight-deadline/ M10  the corridor filter and deadline rule for aircraft, with simulator and recorded results
site/                the public site, generated from the registry and the results
platform/backend/    FastAPI control plane (skeleton)
deploy/              deployment notes
docs/                architecture and module status
tests/
```

## Control plane

```bash
pip install -e ".[platform]"
uvicorn app.main:app --app-dir platform/backend --reload --port 8000
# http://localhost:8000/docs
```

## Licence

Apache License 2.0. See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).
