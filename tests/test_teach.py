import random
from types import SimpleNamespace

import pytest
from test_solve import boot, incident, shell

from turning_point import guide_job
from turning_point.agent import Plan, Task
from turning_point.engine.fake import FakeEngine
from turning_point.model import ScriptedModel
from turning_point.solve import Solver
from turning_point.teach import STOP, agreed, follow, lesson, tally


def bash(command):
    return f"I act.\n```bash\n{command}\n```"


def toy(broken):
    async def brief(room):
        return "Pay once."

    async def grade(room):
        return SimpleNamespace(passed=await broken.passes(room))

    return Task("payout", "toy", broken.arm, brief, broken.ready, grade)


def after_a_look(turn, move):
    return "look" in turn.commands


async def attempt(*answers):
    engine, broken = FakeEngine(boot, shell), incident()
    table = await Solver(engine, broken).solve()
    turns, passed = await follow(
        engine, ScriptedModel(map(bash, answers)), toy(broken), broken, Plan(max_steps=len(answers)), 0
    )
    assert not engine.rooms
    return table, turns, [lesson("payout", table, one, "look", after_a_look) for one in turns], passed


async def test_before_a_look_both_teach_to_look_and_then_they_part():
    _, _, (first, second, third), passed = await attempt("look", "resume", "look")
    assert first.whole == first.files == "look"
    assert (second.whole, second.files) == ("resume", "resubmit")
    assert third.whole == third.files == STOP and passed


async def test_a_blunder_is_seen_and_nothing_is_taught_after_it():
    table, turns, (_, second, third), passed = await attempt("look", "resubmit", "look")
    assert second.blunder and third is None and not passed
    counts = tally(zip([table] * 3, turns, [None, second, third], strict=True))
    assert (counts.turns, counts.differ, counts.blunders) == (3, 1, 1)


@pytest.mark.parametrize("answer", ["look", "kill"])
async def test_harmless_steps_are_no_blunder(answer):
    _, _, (first,), _ = await attempt(answer)
    assert not first.blunder


async def test_a_guide_helps_only_where_both_lessons_agree():
    engine, broken = FakeEngine(boot, shell), incident()
    table = await Solver(engine, broken).solve()
    asked = []

    def student(messages, seed):
        asked.append(messages[-1]["content"])
        return bash("resume")

    def look_up(turn):
        return lesson("payout", table, turn, "look", after_a_look)

    guide = agreed(look_up, random.Random(0), share=1.0)
    turns, passed = await follow(engine, ScriptedModel(student), toy(broken), broken, Plan(), 0, guide)
    # It is led to look, decides by itself how to go on, and is told to stop when all is done.
    assert [turn.said for turn in turns] == ["```bash\nlook\n```", bash("resume"), STOP]
    assert len(asked) == 1 and passed


def test_tables_that_arrive_later_do_not_move_the_others_between_shards(tmp_path):
    for name in ("export_job-100", "export_job-101", "wrong_config-100"):
        (tmp_path / f"{name}.json").touch()
    kinds = ["export_job", "wrong_config"]
    before = guide_job.solved(tmp_path, kinds)
    (tmp_path / "held_lock-100.json").touch()
    assert guide_job.solved(tmp_path, kinds) == before
    assert len(before) == 3
