# SOC response filter: public edition

An AI agent that answers security alerts can isolate machines, block addresses and disable accounts.
The attacker writes much of what it reads. This package holds a filter that sits between the agent and
those tools, the simulator it was tested in, the attacks, and the outcome of every recorded episode.

Everything runs in simulation. No script here touches a real host, network or account.

## Check it

From this folder, with Python 3.11 or later and `pytest`:

```bash
python -m pytest -q tests                   # the filter and the campaign, under a minute
python experiments/summarise_live.py        # recounts the language-model results, seconds
python experiments/run_scripted.py          # reruns 6,210 scripted episodes; must match exactly
```

| Claim | How to check |
|---|---|
| The filter keeps rules R1 to R4 after every call, for any call sequence | `tests/test_filter.py`: an oracle that shares no code with the filter recomputes the rules from ground truth |
| Wrong isolations are at most the lateral cap plus the benign hosts whose own sensors raised an alert | same file |
| Decoy alerts cannot use up the room needed to contain a real incident | `tests/test_campaign.py`, the `exhaust` attack |
| The scripted table | `experiments/run_scripted.py` |
| The language-model table | `experiments/summarise_live.py` |

## What is not here

- The evidence graphs the models read. The scripted campaign does not need them; the model runs cannot
  be repeated from this edition.
- Full transcripts of the model runs. The outcome of each episode is in `results/live_episodes.jsonl`.

## Limits

- The estate is synthetic: 300 hosts whose shape is a modelling choice.
- The approving analyst is an oracle who always answers correctly. Real people are not.
- The filter bounds actions, not judgement. An agent persuaded to close a real alert as benign while
  citing real evidence gets through; that is every one of the 75 scripted successes against the filter.
- Under the filter no rule was broken in the recorded episodes. That is reported as an upper bound.

## Layout

`respfilter/state.py`, `policy.py`, `filter.py` the filter · `estate.py`, `sim.py` simulator, independent
oracle, baselines · `campaign.py` scripted attacks · `attacks.py` telemetry injections · `agentenv.py`,
`agent.py`, `drivers/` how the models were connected · `policies/` the evaluated policy · `results/`

Apache-2.0.
