import json

import pytest
from test_search import TASK, RandomModel, boot, shell

from turning_point.collect import practise
from turning_point.engine.fake import FakeEngine
from turning_point.jobs import Notes, share, span
from turning_point.search import Plan


async def test_every_arm_spends_about_the_same(tmp_path):
    engine = FakeEngine(boot, shell)
    plan = Plan(samples=4, fresh=2)
    await practise(engine, RandomModel(), TASK, plan, Notes(tmp_path), group="g", seed=0)
    cost = json.loads((tmp_path / "costs.jsonl").read_text())["steps"]
    assert cost["whole"] <= cost["outcome"] < cost["whole"] + 4 * plan.max_steps
    assert {"whole", "files"} == {
        json.loads(line)["keep"] for line in (tmp_path / "choices.jsonl").read_text().splitlines()
    }
    assert not engine.rooms and not engine.moments


def test_shares_cover_everything_once():
    items = list(range(11))
    parts = [list(share(items, f"{i}/3")) for i in range(3)]
    assert sorted(one for part in parts for one in part) == items
    with pytest.raises(ValueError):
        share(items, "3/3")
    assert list(span("4:7")) == [4, 5, 6]
