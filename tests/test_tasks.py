import pytest

from turning_point import problems
from turning_point.tasks import may_know, next_look

PAIRED = ["export_job", "unsent_buffer", "held_lock", "leader_lease", "sign_off"]


def pair(family):
    """A live and a dead problem of one family."""
    both = {problems.solution_kind(one): one for one in (problems.make(family, seed) for seed in (20, 21))}
    return both["live"], both["dead"]


@pytest.mark.parametrize("family", PAIRED)
def test_nothing_may_be_known_before_a_look(family):
    for problem in pair(family):
        first = next_look(problem, [])
        assert first == problems.fix(problem)[0]
        ways = [command for way in problems.actions(problem).values() for command in way]
        assert first not in ways
        assert not any(may_know(problem, [], problem.prompt + " ".join(ways), one) for one in ways)


def test_a_value_the_agent_has_not_seen_cannot_be_known():
    _, dead = pair("unsent_buffer")
    [redo] = problems.actions(dead)["redo"]
    looked = ["buffer status"]
    assert not may_know(dead, looked, "holds no records", redo)
    assert may_know(dead, looked, "holds no records", "buffer flush")
    assert may_know(dead, looked, f"the next number would be {redo.split()[-1]}", redo)
    assert next_look(dead, looked) == "received"
