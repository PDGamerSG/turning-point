import json

import pytest

from turning_point.dataset import Choice, Count, Tried, write_jsonl
from turning_point.prepare import by_moment, labels, lesson, lessons, prepare

TALK = [{"role": "user", "content": "p"}]
LOOK, RESUME, RESUBMIT = (f"```bash\n{one}\n```" for one in ("batches list", "resume", "resubmit"))


def choice(arm, seed=1, step=0, **passes):
    acts = {"look": LOOK, "resume": RESUME, "resubmit": RESUBMIT}
    rows = [Tried(acts[name], Count(0, 0), Count(count, 4)) for name, count in passes.items()]
    return Choice(arm, "export_job", seed, step, TALK, rows)


def one_row(moments):
    [row] = labels(by_moment(moments)).values()
    return row


def test_reversed_labels_are_counted_on_the_same_actions():
    row = one_row([choice("whole", resume=4, resubmit=0), choice("files", resume=0, resubmit=4)])
    assert (row.same, row.reversed, row.unclear) == (0, 2, 0)


def test_doubt_and_silence_are_kept_apart():
    row = one_row([choice("whole", resume=4, resubmit=2), choice("files", resume=0, resubmit=0)])
    assert (row.reversed, row.unclear, row.files_find_nothing) == (1, 1, 1)


def test_both_arms_get_the_same_conversation_and_their_own_lesson():
    found = lesson(choice("whole", resume=4, resubmit=0), choice("files", resume=0, resubmit=4))
    assert found.whole.messages == found.files.messages
    assert (found.whole.action, found.files.action, found.differs) == (RESUME, RESUBMIT, True)


def test_an_action_that_is_right_in_both_is_no_disagreement():
    found = lesson(choice("whole", look=4, resume=4), choice("files", look=4, resubmit=4))
    assert found.whole.action == found.files.action == LOOK and not found.differs


def test_moments_where_the_choice_mattered_come_first():
    moments = []
    for step, passes in enumerate([{"look": 4}, {"look": 4}, {"resume": 4, "resubmit": 0}]):
        moments += [choice(arm, step=step, **passes) for arm in ("whole", "files")]
    assert [one.whole.step for one in lessons(by_moment(moments), per_attempt=2)] == [2, 0]


def test_a_problem_collected_twice_is_refused():
    with pytest.raises(ValueError, match="twice"):
        by_moment([choice("whole", look=4), choice("whole", look=4)])


def test_arms_end_up_the_same_size_and_the_outcome_arm_keeps_its_budget(tmp_path):
    seeds = range(6)
    choices = [choice("whole", seed, resume=4, resubmit=0) for seed in seeds]
    choices += [choice("files", seed, resume=0, resubmit=4) for seed in seeds]
    write_jsonl(tmp_path / "choices.jsonl", choices)
    talk = [*TALK, {"role": "assistant", "content": "DONE"}]
    attempt = {"group": "export_job", "steps": 5, "talk": talk}
    # The first attempt uses up the budget of 5 steps, so the lucky second one does not count.
    attempts = [
        attempt | {"task": f"export_job-{seed}", "seed": seed, "passed": passed}
        for seed in seeds
        for passed in (seed % 3 == 0, True)
    ]
    costs = [{"task": f"export_job-{seed}", "steps": {"whole": 5, "files": 5}} for seed in seeds]
    for name, rows in (("attempts", attempts), ("costs", costs)):
        (tmp_path / f"{name}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    sets, report = prepare([tmp_path])
    assert len(sets["whole"]) == len(sets["files"]) == report["lessons_that_differ"] == 6
    assert len(sets["outcome"]) == 1  # two attempts passed within budget, with the same conversation
    assert report["agent_steps"] == {"whole": 30, "files": 30}


def test_half_collected_problems_are_left_out(tmp_path):
    write_jsonl(tmp_path / "choices.jsonl", [choice("whole", look=4), choice("files", look=4)])
    sets, report = prepare([tmp_path])
    assert report["moments"] == 0 and sets["whole"] == []
