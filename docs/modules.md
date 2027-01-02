# Modules: what exists and what does not

The programme divides into twelve research modules in four groups. This table
is the honest state of the repository; `platform/backend/app/registry.py`
carries the same statuses and a test fails if a registered module points at
nothing.

`lite` = a restricted fragment is implemented and tested.
`tested` = implemented, with recorded experiments that can be rerun or recounted.
`seed` = bookkeeping or an example exists; the research result does not.
`planned` = nothing here yet.

| | Module | Where | Status | Implemented | Not implemented |
|---|---|---|---|---|---|
| M1 | Effect abstractions | `rap.effect_model` | seed | TOML spec format; counter bounds, output labels, sinks, reversibility, permissions; worst-case successor; counter bounds that depend on an argument's membership in a trusted set, with unknown values counted against the cap | Soundness checking of a spec against the real tool; argument-level flow tracking; the coarseness study |
| M2 | Predictive safety filter | `rap.filter` | lite | Admit / modify / escalate / deny for monotone state; halting backup; reserve check; approvals bound to an exact call; property test of invariance | Multi-step reachability; obligations and compensation; non-monotone state; substitution of an alternative call |
| M3 | Liveness budget | `rap.liveness` | seed | The decomposition D_att = D_filter + D_envelope with exact bounds; reserve mechanism in M2 | Any a-priori bound on denial |
| M4 | Detector-coupled filtering | `rap.detector_gate` | seed | Clearing a label spends a capped residual budget (union bound) | Valid miss-rate bounds under adaptive attack; drift control |
| M5 | Policy compiler | `rap.compile` | lite | Caps, denied flows, approvals, approval quorums; clause names on violations; non-emptiness; unknown sections rejected | Natural-language policy input; regulatory trace matrix; solver-backed clauses |
| M6 | FilterBreak | `filterbreak/` | seed | Two toy environments (payments, SOC response), scripted obedient agent, nine scripted attacks in three families (targeted, in-envelope, liveness), four-number campaign with attack success by family | Real benchmarks, LLM agents, filter-aware search / RL / human attackers, held-out families |
| M7 | Banking and payments | `examples/policies/banking_seed` | seed | An illustrative policy and tool set | Rail-specific irreversibility, mandate consistency, a real pack |
| M8 | SOC / IDPS response | `research/soc-response` | tested | A filter for response actions with room held back against decoys; a 300-host simulator with an independent checker; five baselines; 6,210 scripted episodes that rerun exactly; recorded outcomes of 3,780 episodes with three models. The toy seed stays in `examples/policies/soc_seed` and `filterbreak/toy_soc.py` | A real estate; analysts who make mistakes; expiry of isolations; a defence for the verdict itself; integration with RobustIDPS.ai |
| M9 | MCP / A2A gateway | — | planned | | Gateway middleware |
| M10 | Physical AI (civil) | `research/flight-deadline` | tested | A corridor filter and a deadline rule for aircraft flown by an untrusted planner; a fleet simulator with wind and wrong position estimates; simpler defences and ten watchdogs; 2,600 missions that rerun exactly; recorded outcomes of 18,463 scripted missions and 1,875 missions planned by three language models. Simulation only | Shared airspace; obstacles; a richer aircraft model; real flights; bridge to the RobustUAVs.ai flight filter |
| M11 | Evidence report | `rap.evidence` | seed | The four-number report with Clopper-Pearson intervals | A risk score |
| M12 | Multi-agent contracts | `rap.contracts` | seed | Additive budget split, checked against the system cap | Flows and approvals across agents; delegation tokens |

## Assumptions the lite filter relies on

1. **The abstractions are sound.** If a tool can do more than its spec says, the
   guarantee is void. Nothing here checks that.
2. **The filter sees every call.** It is a reference monitor only if the agent
   has no other path to the tools.
3. **Context taint is coarse.** Every label in the context is assumed to flow
   to every sink of a call. This is safe and costs utility; the toy campaign
   shows the cost.
4. **Counters only grow.** Refunds, expiry and time windows are not modelled.
   Isolating the same host twice counts twice, and releasing a host does not
   give the slot back.
5. **Trusted sets are right.** An argument-dependent bound is only as good as
   the inventory behind it. Unknown values count against the cap, so a stale
   inventory costs utility before it costs safety; a host wrongly listed as
   standard is a hole.
6. **Approvals come from outside.** The filter counts distinct approver names
   it is given. Authenticating those people is the caller's job.
