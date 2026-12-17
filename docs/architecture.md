# Architecture

## The formal frame

An agent is a discrete-time system `x⁺ = f(x, u, w)`.

| Symbol | Meaning | In the code |
|---|---|---|
| state `x` | permissions; labels touched; effects committed; counters | `rap.state.State` |
| input `u` | the tool call the LLM proposes | `rap.state.ToolCall` |
| disturbance `w` | the tool's output, chosen by the adversary | never observed by the filter; bounded by the abstraction |
| abstraction `α` | sound over-approximation of what a call can change | `rap.effect_model.ToolSpec` |
| safe set `S` | compiled from written policy | `rap.compile.SafeSet` |
| filter | admits `u` only if a certified backup keeps `x ∈ S` for every `w` | `rap.filter.SafetyFilter` |

Approvals are the one-shot exception to monotonicity: an approval names a
tool or an exact call and the person who gave it, and the call that uses it
consumes it. In the lite fragment every other state component is monotone and `S` is a set of
upper bounds. Two consequences, both used by the code: the reachable set over
`w` has a greatest element, so one successor is checked instead of a set; and
`S` is closed under halting, so the filter can always refuse and remain safe.
The second gives safety and no liveness, which is why the `reserve` argument
and the denial accounting exist.

## What was taken from the sibling platforms

RobustAgents.ai follows the shape of RobustIDPS.ai and RobustUAVs.ai where the
shape fits, and deliberately does not copy pages with nothing behind them.

| Pattern in the siblings | Here |
|---|---|
| FastAPI control plane, stateless about results | `platform/backend/app/main.py` |
| One uniform registry the client renders without special cases | `app/registry.py`, keyed by research module |
| "Nothing is hard-coded": every number traces to a file or a live call | All endpoints call into `rap`; no constants served |
| A registered item with nothing behind it fails CI | `tests/test_platform.py::test_registry_points_at_things_that_exist` |
| Certificate engine | `rap.certlog` (hash chain) and `rap.evidence` (bounds) |
| Systemd unit bound to loopback behind Caddy | `deploy/` |

Not carried over yet, with the reason:

| Sibling component | Why not yet |
|---|---|
| Web and mobile client | No results to show; a client comes after the first benchmark campaign |
| Copilot with a symmetric tool registry and four LLM providers | Useful once there are runs to ask about |
| Job plane (DB-backed worker), Postgres, Redis, sessions, auth | The current API is pure functions; needed when campaigns run server-side |
| Detector suites and domain datasets | Belong to the siblings; M4 wraps a detector, it does not ship one |

## One library, three surfaces

`rap` is the single source. The intended consumers:

- **RobustIDPS.ai** runs the filter as a sidecar in front of agent tool calls
  and gates automated response actions (M8).
- **RobustUAVs.ai** already has a continuous-state flight filter; the shared
  piece is the abstraction and certificate format (M10).
- **RobustAgents.ai** itself: the gateway (M9) and the evidence service.

## Build order

1. `rap` core and tests *(this commit)*.
2. Benchmark harness for public agent benchmarks, with real LLM agents.
3. FilterBreak tracks that attack the filter itself: abstraction attacks,
   in-envelope sequences, liveness attacks, held-out families.
4. Gateway middleware, then the job plane, then a client.
