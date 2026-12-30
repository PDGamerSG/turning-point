import json

import pytest
from test_search import TASK, RandomModel, boot, shell

from turning_point.collect import practise
from turning_point.dataset import Choice, from_attempts, good_actions, read_jsonl
from turning_point.engine.fake import FakeEngine
from turning_point.jobs import Notes, share, span
from turning_point.search import Plan


async def test_every_arm_spends_about_the_same(tmp_path):
    engine = FakeEngine(boot, shell)
    plan = Plan(samples=10, fresh=2)
    await practise(engine, RandomModel(), TASK, plan, Notes(tmp_path), group="g", seed=0)
    cost = json.loads((tmp_path / "costs.jsonl").read_text())["steps"]
    assert cost["whole"] <= cost["outcome"] < cost["whole"] + 4 * plan.max_steps
    choices = read_jsonl(tmp_path / "choices.jsonl", Choice)
    good = {
        arm: good_actions([one for one in choices if one.arm == arm], min_copies=2)
        for arm in ("whole", "files")
    }
    first = {arm: [one.action for one in rows if one.step == 0] for arm, rows in good.items()}
    assert "resume" in first["whole"][0] and "resubmit" in first["files"][0]
    assert not engine.rooms and not engine.moments


def test_shares_cover_everything_once():
    items = list(range(11))
    parts = [list(share(items, f"{i}/3")) for i in range(3)]
    assert sorted(one for part in parts for one in part) == items
    with pytest.raises(ValueError):
        share(items, "3/3")
    assert list(span("4:7")) == [4, 5, 6]


def test_only_passed_attempts_become_examples():
    talk = [
        {"role": "system", "content": "s"},
        {"role": "user", "content": "p"},
        {"role": "assistant", "content": "Look.\n```bash\nps\n```"},
        {"role": "user", "content": "exit code 0"},
        {"role": "assistant", "content": "DONE"},
    ]
    assert from_attempts("outcome", "g", 1, talk, False) == []
    made = from_attempts("outcome", "g", 1, talk, True)
    assert [(one.step, len(one.messages), one.action) for one in made] == [
        (0, 2, "Look.\n```bash\nps\n```"),
        (1, 4, "DONE"),
    ]
