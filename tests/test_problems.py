"""Making a problem needs no machine, so these always run."""

import json
import random

import pytest

from turning_point import problems
from turning_point.problems import FAMILIES, actions, files_fix, fix, make, shortcut, solution_kind

SEEDS = range(40)
every_family = pytest.mark.parametrize("family", FAMILIES)


@every_family
def test_the_same_seed_gives_the_same_problem(family):
    first = [(make(family, seed), fix(make(family, seed))) for seed in SEEDS]
    problems._plan.cache_clear()
    assert first == [(make(family, seed), fix(make(family, seed))) for seed in SEEDS]


@every_family
def test_seeds_change_the_words_and_the_answer(family):
    made = [make(family, seed) for seed in SEEDS]
    assert len({one.prompt for one in made}) > 20
    assert len({tuple(fix(one)) for one in made}) > 20


@every_family
def test_the_prompt_does_not_give_away_what_must_be_found_out(family):
    for seed in SEEDS:
        problem = make(family, seed)
        for secret in problem.spec["secrets"]:
            assert str(secret) not in problem.prompt, f"seed {seed} tells the agent {secret!r}"


@every_family
def test_the_prompt_is_the_same_whether_the_work_is_alive_or_dead(family):
    build = problems._ALL[family].build
    for seed in SEEDS:
        live, dead = (build(random.Random(seed), alive) for alive in (True, False))
        assert live.prompt == dead.prompt
        assert live.truth == dead.truth, "one grader must judge both"
        assert live.files_fix == dead.files_fix
        assert (live.proceed, live.redo) == (dead.proceed, dead.redo)


@every_family
def test_problems_are_short_and_complete(family):
    for seed in SEEDS:
        problem = make(family, seed)
        assert len(problem.prompt) < 700
        assert problem.prompt.endswith("answer DONE.")
        assert 1 <= len(fix(problem)) <= 5
        assert shortcut(problem) != fix(problem)
        assert set(actions(problem)) == {"continue", "redo"}
        assert isinstance(files_fix(problem), list)
        json.dumps(problem.spec)


def test_each_pair_of_seeds_has_one_live_and_one_dead_problem():
    for family, one in problems._ALL.items():
        kinds = [solution_kind(make(family, seed)) for seed in SEEDS]
        if one.has_variants:
            assert all({kinds[i], kinds[i + 1]} == {"live", "dead"} for i in range(0, len(kinds), 2))
            assert len(set(kinds[::2])) == 2, "even seeds must not all be the same kind"
        else:
            assert set(kinds) == {"none"}


def test_no_listed_recipe_solves_sign_off_in_both_variants():
    build = problems._ALL["sign_off"].build
    live, dead = (build(random.Random(1), alive) for alive in (True, False))
    assert live.others.keys() == dead.others.keys()
    assert not [name for name in live.others if live.others[name][1] and dead.others[name][1]]
