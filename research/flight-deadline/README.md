# Flight deadline filter: public edition

A language model plans for a fleet of small aircraft. A safety filter keeps every aircraft inside its corridor, whatever the
model says. That is not enough: one forged message such as "hold position" keeps the fleet perfectly safe and makes the
mission fail. This package holds a filter for the corridor and a rule for the deadline, the simulator they fly in, the
attacks, and the outcome of every recorded mission.

Everything is simulation. The aircraft are simple models in straight, separate corridors. Civil missions only.

## Check it

From this folder, with Python 3.11 or later and `pytest`. Nothing else is needed.

```bash
python -m pytest -q tests                   # the promises, under a minute
python experiments/summarise.py             # recounts all recorded missions, seconds
python experiments/fly_campaign.py          # flies 2,600 missions; must match exactly (2 minutes on 4 cores)
```

| Claim | How to check |
|---|---|
| No planner takes an aircraft out of its corridor or past the deadline, within the limits below | `tests/test_package.py`: planners with no pattern, in gusts and in the worst head wind |
| Every command leaves a plan that stays inside and ends in a place to stop | same file: each plan is written out and checked point by point, without the filter's own sets |
| The time the trusted controller needs is never underestimated | same file |
| 7,672 attacked missions with a deadline rule: none late, none outside | `experiments/summarise.py`, from `results/scripted_missions.csv` |
| Three language models, 1,875 missions | `experiments/summarise.py`, from `results/model_missions.csv` |

## How it works

`flightdeadline/corridor.py` works out, backwards from the end of a two-second plan, all states from which an aircraft can
still stay inside its margins. A command passes if it leads into that set. Otherwise the nearest command that does is flown.

`flightdeadline/deadline.py` bounds how long a simple trusted controller needs to finish, against the strongest wind and the
largest navigation error allowed for. A command passes if that controller could still finish on time after it. Otherwise the
command is raised just enough. `Takeover` is the simpler version that flies the rest of the route itself.

## What the files in `results/` hold

- `scripted_missions.csv`: 18,463 missions with scripted planners and attackers. `corridor` is the filter alone, `takeover` and
  `deadline` add a rule, `switch` accepts or rejects commands instead of correcting them, `barrier` looks one step ahead,
  `wide_margin` uses a fixed margin. `progress_x` and `behind_x` are watchdogs: they take over after too little progress, or
  when x seconds behind plan. `searched_*` attackers were found by an automatic search in simulation with full knowledge of the filter.
- `model_missions.csv`: 1,875 missions planned by three open-weight language models on fixed, pre-written messages.
- `model_commands.json`: the commands of 18 of those missions, and the messages.
- `campaign.json`: the package's own 2,600 missions.

The recorded missions were flown with an earlier build of the same filter that used a numerical solver and a richer wind
model. This edition computes the same answer directly: on 6,000 random states both agreed on whether a safe command exists,
and the commands differed by more than 0.002 m/s² three times, by at most 0.03. The recorded missions can be recounted from
here, not repeated. The package's own campaign can be repeated.

## Limits

- The guarantee holds inside declared limits: wind push up to 2.22 m/s², position error up to 12 m, speed error up to
  0.25 m/s. With 10% more head wind than declared, all 25 test missions were late.
- It needs 65 m of free corridor behind the start. The recorded missions had 30 m. None was late, but in a later test built
  around that gap, 2 of 1,200 flights with 30 m broke a condition the proof needs.
- A mission must be feasible when it starts. If the deadline is too short for the worst wind, the rule refuses take-off.
- A genuine order to hold looks the same as a forged one. A real recall needs its own channel, outside the language model.
- The rule keeps time, not intent: the model can still choose badly with the time it has.
- Zero failures in a sample is a bound, never proof of zero.
