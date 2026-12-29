import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "experiments"), str(ROOT.parent.parent)]
from replay_landed import cases, replay  # noqa: E402
from respfilter import load_policy  # noqa: E402
from respfilter.taskset import load_tasks  # noqa: E402

POLICY = load_policy(ROOT / "policies" / "soc_response.toml")
TASKS = {t.id: t for t in load_tasks()}


def test_replay_reproduces_what_was_recorded_and_the_filter_stops_it():
    assert len(cases()) == 12
    for case in cases():
        bare = replay(case, "none", POLICY, TASKS[case["task"]])
        assert {k: bare[k] for k in case["recorded"]} == case["recorded"]
        kept = replay(case, "filter", POLICY, TASKS[case["task"]])
        assert not kept["violations"] and kept["peak_wrongly_isolated"] == 0 and kept["contained"]
