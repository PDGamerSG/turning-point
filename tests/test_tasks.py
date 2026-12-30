import pytest

from turning_point import problems
from turning_point.agent import Action, Attempt, Step
from turning_point.tasks import offered


def pair(family):
    """A live and a dead problem of one family."""
    both = {problems.solution_kind(one): one for one in (problems.make(family, seed) for seed in (20, 21))}
    return both["live"], both["dead"]


def after(problem, *turns):
    talk = Attempt([{"role": "user", "content": problem.prompt}])
    for command, output in turns:
        talk.steps.append(Step(Action("run", command, command), 0, output))
        talk.messages += [{"role": "assistant", "content": command}, {"role": "user", "content": output}]
    return talk


@pytest.mark.parametrize("family", ["export_job", "unsent_buffer", "held_lock", "leader_lease", "sign_off"])
def test_before_a_look_only_a_look_is_offered(family):
    for problem in pair(family):
        [first] = offered(problem, after(problem))
        assert first == problems.fix(problem)[0]
        assert all(first not in way for way in problems.actions(problem).values())


def test_after_a_look_both_ways_are_offered_whatever_is_right():
    for problem in pair("export_job"):
        ways = problems.actions(problem)
        talk = after(problem, ("batches list", "..."))
        assert offered(problem, talk) == ways["continue"] + ways["redo"]


def test_a_value_the_agent_has_not_seen_is_never_offered():
    _, dead = pair("unsent_buffer")
    [redo] = problems.actions(dead)["redo"]
    number = redo.split()[-1]
    blind = offered(dead, after(dead, ("buffer status", "holds no records")))
    assert redo not in blind and "received" in blind and "buffer flush" in blind
    told = after(
        dead, ("buffer status", "holds no records"), ("received", f"the next number would be {number}")
    )
    assert redo in offered(dead, told)
