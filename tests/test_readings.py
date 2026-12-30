import sys
from dataclasses import replace
from pathlib import Path

import pytest

from turning_point import problems
from turning_point.engine import Result
from turning_point.engine.fake import FakeEngine
from turning_point.exam import Answer
from turning_point.readings import ARMS, PLANNED, ever_redid, planned, readings


def say(*lines):
    return [{"role": "assistant", "content": f"```bash\n{one}\n```"} for one in lines]


def sat(arm, task, passed=True, *lines):
    return Answer(arm, task, task.rpartition("-")[0], passed, len(lines), say(*lines))


def everything(passes=lambda arm, task: True):
    return [sat(arm, task, passes(arm, task)) for arm in ARMS for task in sorted(PLANNED)]


def test_the_planned_exam_is_168_problems_and_three_arms():
    assert len(PLANNED) == 168
    assert len(planned(everything())) == 3 * 168


@pytest.mark.parametrize(
    ("spoil", "says"),
    [
        (lambda rows: [one for one in rows if one.task != "held_lock-10003"], "1 missing"),
        (lambda rows: [one for one in rows if one.group != "sign_off"], "24 missing"),
        (lambda rows: [one for one in rows if one.arm != "files"], "planned were"),
        (lambda rows: [*rows, *(sat(arm, "export_job-101") for arm in ARMS)], "1 not planned"),
        (lambda rows: [*rows, rows[0]], "sat more than once"),
        (lambda rows: [replace(rows[0], group="poison_job"), *rows[1:]], "is filed under"),
    ],
)
def test_anything_but_the_planned_exam_is_refused(spoil, says):
    """The frozen report accepts all but the double sitting."""
    with pytest.raises(ValueError, match=says):
        planned(spoil(everything()))


def test_one_kind_alone_can_decide_the_main_question_and_is_then_seen():
    made = readings(everything(lambda arm, task: arm != "files" or not task.startswith("held_lock")))
    assert made["main_no_result_as_fail"]["chance"] < 0.05
    assert made["main_without_held_lock"]["chance"] == 1
    assert made["by_kind"]["held_lock"]["gap"] == 24 and made["kinds_ahead"] == {"whole": 1, "files": 0}


def test_no_result_is_counted_for_each_arm_and_as_a_fail_in_the_second_reading():
    rows = [
        replace(one, passed=None) if one.arm == "files" and one.task.endswith("0") else one
        for one in everything()
    ]
    made = readings(rows)
    lost = sum(task.endswith("0") for task in PLANNED)
    assert made["no_result"] == {"base": 0, "files": lost, "whole": 0}
    assert made["main_no_result_as_fail"]["only_first"] == lost


def test_doing_live_work_again_after_continuing_it_is_seen():
    task = next(
        name
        for name in sorted(PLANNED)
        if name.startswith("export_job")
        and problems.solution_kind(problems.make("export_job", int(name[-5:]))) == "live"
    )
    way = problems.actions(problems.make("export_job", int(task[-5:])))
    first, again = way["continue"][0], way["redo"][0]
    assert problems.first_move(problems.make("export_job", int(task[-5:])), [first, again]) == "continue"
    assert ever_redid(sat("files", task, False, first, again))
    assert not ever_redid(sat("whole", task, True, "batches list", first))


def test_some_fixed_lists_win_both_versions():
    """Why beating a rule without thinking is not enough: docs/exam-addendum.md, section 2."""
    sys.path.append(str(Path(__file__).parent.parent / "scripts"))
    from blind_recipes import best, for_both

    assert best("leader_lease", 1)[0] == 12
    assert best("leader_lease", 2)[0] == 24
    assert best("export_job", 4)[0] == 12
    assert for_both("export_job") is None and for_both("held_lock")


async def test_the_second_way_is_only_gone_after_a_refusal():
    sys.path.append(str(Path(__file__).parent.parent / "scripts"))
    pytest.importorskip("virtax")
    from play_rules import follow

    def shell(state, command, user):
        return Result(1 if command == "resume" and not state.memory.get("alive") else 0, "")

    for alive, given in ((True, ["resume"]), (False, ["resume", "resubmit"])):
        room = await FakeEngine(lambda state, alive=alive: state.memory.update(alive=alive), shell).start(
            "toy"
        )
        assert await follow(room, [["resume"], ["resubmit"]]) == given
