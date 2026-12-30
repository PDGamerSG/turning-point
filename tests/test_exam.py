from dataclasses import replace

import pytest
from test_solve import boot, incident, shell
from test_teach import bash, toy

from turning_point.agent import RULE, Plan
from turning_point.engine import EngineError
from turning_point.engine.fake import FakeEngine
from turning_point.exam import Answer, checked, compare, exam, scores
from turning_point.model import ScriptedModel

TASK = toy(incident())


def guess(messages, seed):
    """Tries something once, then stops."""
    return "DONE" if len(messages) > 2 else bash(["resume", "resubmit"][seed % 2])


def answers(arm, passed):
    return [Answer(arm, f"t{i}", "g", ok, 1, []) for i, ok in enumerate(passed)]


def test_scores_leave_out_missing_results():
    rows = {(one.arm, one.group): one for one in scores(answers("whole", [True, False, None, True]))}
    assert (rows["whole", "all"].passes, rows["whole", "all"].runs) == (2, 3)
    assert rows["whole", "g"].low < 2 / 3 < rows["whole", "g"].high


def test_compare_pairs_by_problem():
    whole = answers("whole", [True] * 9 + [False, None])
    files = answers("files", [True] + [False] * 8 + [True, True])
    seen = compare(whole + files, "whole", "files")
    assert (seen.problems, seen.only_first, seen.only_second) == (10, 8, 1)
    assert seen.gain == pytest.approx(0.7)
    assert seen.chance == pytest.approx(2 * 10 / 512)
    assert seen.low <= seen.gain <= seen.high


def test_compare_refuses_strangers():
    with pytest.raises(ValueError):
        compare(answers("whole", [True]), "whole", "files")


async def test_exam_runs_and_cleans_up():
    engine = FakeEngine(boot, shell)
    got = await exam(
        engine,
        ScriptedModel(guess),
        [(replace(TASK, name=f"t{i}"), "g") for i in range(12)],
        arm="base",
        plan=Plan(),
        seed=0,
    )
    assert {one.passed for one in got} == {True, False}
    assert not engine.rooms


async def test_a_machine_failure_is_tried_again_and_never_a_fail():
    engine = FakeEngine(boot, shell)
    real, calls = engine.start, []

    async def start(image):
        calls.append(image)
        if len(calls) < 3:
            raise EngineError("no room")
        return await real(image)

    engine.start = start
    got = await exam(engine, ScriptedModel(guess), [(TASK, "g")], arm="base", plan=Plan(), seed=0)
    assert got[0].passed is None and len(calls) == 2


def test_an_incomplete_or_doubled_exam_is_refused():
    whole, files = answers("whole", [True, False]), answers("files", [True, False])
    assert len(checked(whole + files)) == 4
    with pytest.raises(ValueError, match="missing"):
        checked(whole + files[:1])
    with pytest.raises(ValueError, match="more than once"):
        checked(whole + files + files[:1])


async def test_the_follow_up_rule_is_told_and_nothing_else_changes():
    told = {}
    for rule in ("", RULE):
        engine = FakeEngine(boot, shell)
        [one] = await exam(
            engine, ScriptedModel(guess), [(TASK, "g")], arm="base", plan=Plan(rule=rule), seed=0
        )
        told[rule] = one.talk
    plain, ruled = told[""], told[RULE]
    assert ruled[0]["content"] == plain[0]["content"] + RULE and ruled[1:] == plain[1:]
