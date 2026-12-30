"""The search on a toy machine: one paid-out export that must be delivered exactly once.

The request is on disk. The half-done work is only in memory. While the work is alive, resuming is right and
sending the request again pays twice. After a reboot it is the other way round.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

import pytest

from turning_point.agent import Action
from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine
from turning_point.model import Reply
from turning_point.search import Candidate, Plan, Task, draw_seed, explore, turning_point, worth_checking


def boot(state):
    state.memory["work"] = "none"
    state.disk.setdefault("paid", 0)


def shell(state, command, user):
    if command == "arm":
        state.memory["work"] = "paused"
    elif command == "resume":
        if state.memory["work"] != "paused":
            return Result(1, "nothing to resume")
        state.memory["work"] = "none"
        state.disk["paid"] += 1
    elif command == "resubmit":
        state.disk["paid"] += 1 + (state.memory["work"] == "paused")
        state.memory["work"] = "none"
    return Result(0, f"work={state.memory['work']} paid={state.disk['paid']}")


@dataclass
class Verdict:
    passed: bool


async def nothing(room):
    return None


async def arm(room):
    await room.run("arm", user="world")


async def grade(room):
    return Verdict("work=none paid=1" in (await room.run("look")).output)


class RandomModel:
    """Tries something once, then stops."""

    async def reply(self, messages, *, seed, temperature, max_tokens=256):
        if len(messages) > 2:
            return Reply("DONE")
        return Reply(f"```bash\n{random.Random(seed).choice(['resume', 'resubmit'])}\n```")


async def brief(room):
    return "Deliver the export exactly once."


TASK = Task("payout", "toy", arm, brief, nothing, lambda attempt: [], grade)


def fresh_counts(choice):
    return {one.action.command: (one.fresh_passes, one.fresh_copies) for one in choice.candidates}


@pytest.mark.parametrize("seed", range(5))
async def test_files_only_copies_teach_the_opposite(seed):
    engine = FakeEngine(boot, shell)
    found = await explore(engine, RandomModel(), TASK, Plan(samples=8), seed=seed, keeps=("whole", "files"))
    first = {one.keep: one for one in found.choices if one.step == 0}
    assert fresh_counts(first["whole"])["resume"] == (4, 4)
    assert fresh_counts(first["whole"])["resubmit"][0] == 0
    assert fresh_counts(first["files"])["resubmit"] == (4, 4)
    assert fresh_counts(first["files"])["resume"][0] == 0
    assert not engine.rooms and not engine.moments


@pytest.mark.parametrize("seed", range(5))
async def test_both_kinds_of_copy_check_the_same_actions(seed):
    engine = FakeEngine(boot, shell)
    found = await explore(engine, RandomModel(), TASK, Plan(samples=8), seed=seed, keeps=("whole", "files"))
    whole, files = (one for one in found.choices if one.step == 0)
    assert {k: n for k, (_, n) in fresh_counts(whole).items()} == {
        k: n for k, (_, n) in fresh_counts(files).items()
    }


def test_draw_seeds_do_not_repeat():
    seeds = {
        draw_seed(name, 1, part, t, i) for name in "ab" for part in "xy" for t in range(20) for i in range(99)
    }
    assert len(seeds) == 2 * 2 * 20 * 99


async def test_both_kinds_of_copy_see_the_same_actions():
    engine = FakeEngine(boot, shell)
    found = await explore(engine, RandomModel(), TASK, Plan(samples=6), seed=3, keeps=("whole", "files"))
    by_step: dict[int, list] = {}
    for choice in found.choices:
        by_step.setdefault(choice.step, []).append({one.action.text: one.copies for one in choice.candidates})
    assert all(whole == files for whole, files in by_step.values())


async def test_a_broken_machine_is_no_result():
    engine = FakeEngine(boot, shell)

    async def broken(room):
        if room.id != "fake-1":
            raise EngineError("gone")
        return Verdict(False)

    task = Task("payout", "toy", arm, brief, nothing, lambda attempt: [], broken)
    found = await explore(engine, RandomModel(), task, Plan(samples=3), seed=1)
    assert found.no_result["whole"] == 3 * len(found.attempt.steps)
    assert all(choice.copies == 0 for choice in found.choices)
    assert not engine.rooms and not engine.moments


def test_turning_point_needs_evidence():
    clear = turning_point([(11, 12), (12, 12), (0, 12), (0, 12)], passed=False)
    assert clear is not None and clear.step == 1
    assert turning_point([(2, 3), (1, 3)], passed=False) is None
    assert turning_point([(5, 12), (4, 12), (3, 12)], passed=False) is None
    assert turning_point([(12, 12)], passed=True) is None


def test_the_last_step_can_be_the_turning_point():
    lost = turning_point([(11, 12), (12, 12)], passed=False)
    assert lost is not None and lost.step == 1


def test_copies_are_only_spent_where_the_choice_made_a_difference():
    one, two = Action("run", "a", "a"), Action("run", "b", "b")
    assert worth_checking([[Candidate(one, 2, 2), Candidate(two, 2, 2)]], one) == []
    assert worth_checking([[Candidate(one, 0, 2)], [Candidate(one, 0, 2)]], one) == []
    assert worth_checking([[Candidate(one, 2, 2)], [Candidate(one, 0, 2)]], one) == [one]
    assert worth_checking([[Candidate(one, 0, 2), Candidate(two, 2, 2)]], one) == [two, one]
