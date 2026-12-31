"""The paper rules must agree with what the problems say about themselves, and must notice a wrong table."""

import copy
import json
from collections import deque
from pathlib import Path

import pytest

from turning_point.paper import (
    DEPTH,
    canonical,
    differences,
    distances,
    main,
    paper,
    undecided,
    way_out,
)
from turning_point.problems import (
    FAMILIES,
    beyond_repair,
    files_fix,
    fix,
    make,
    moves,
    other_ways,
    shortcut,
)

every_family = pytest.mark.parametrize("family", FAMILIES)


def play(problem, commands, *, cut=False):
    """Carry out the commands that change something. A look is not a move, and paper has none."""
    rules = paper(problem)
    state = rules.after(rules.armed(), None) if cut else rules.armed()
    for command in commands:
        if command in moves(problem) or command.startswith("svc st"):
            state = rules.after(state, command)
    return rules, state


@every_family
def test_paper_agrees_with_what_each_problem_says_about_itself(family):
    for seed in range(12):
        problem = make(family, seed)
        for commands, right, cut in [
            ([], False, False),
            (fix(problem), True, False),
            (shortcut(problem), False, False),
            (files_fix(problem), bool(files_fix(problem)), True),
            *((ways, right, False) for ways, right in other_ways(problem).values()),
        ]:
            if any("||" in command for command in commands):
                continue
            rules, state = play(problem, commands, cut=cut)
            assert rules.passes(state) == right, (seed, commands, cut)


@every_family
def test_what_is_called_beyond_repair_has_no_way_out_on_paper(family):
    for seed in (0, 1):
        problem = make(family, seed)
        rules, found = paper(problem), 0
        for first in moves(problem):
            state = rules.after(rules.armed(), first)
            if beyond_repair(problem, state):
                found += 1
                assert way_out(rules, state, moves(problem)) is None, first
            else:
                assert len(way_out(rules, state, moves(problem))) <= DEPTH, first
        assert found or family in ("wrong_config", "leader_lease")


def solved_on_paper(family: str, seed: int) -> dict:
    """A small table in the solver's format, made without machines."""
    problem = make(family, seed)
    rules = paper(problem)
    states, line = [rules.armed()], deque([0])
    known = {canonical(states[0]): 0}
    positions = []

    def number(state):
        key = canonical(state)
        if key not in known:
            known[key] = len(states)
            states.append(state)
            line.append(known[key])
        return known[key]

    while line:
        at = line.popleft()
        lost = beyond_repair(problem, states[at])
        after = {} if lost else {move: number(rules.after(states[at], move)) for move in moves(problem)}
        cut = None if lost else number(rules.after(states[at], None))
        positions.append(
            {
                "id": at,
                "state": states[at],
                "passes": rules.passes(states[at]),
                "after": after,
                "after_cut": cut,
                "lost_because": lost,
                "wins_in": None,
            }
        )
    won = distances(positions)
    for one in positions:
        one["wins_in"] = won.get(one["id"])
    return {"name": f"{family}-{seed}", "moves": moves(problem), "positions": positions}


@pytest.mark.parametrize("family", ["export_job", "wrong_config", "poison_job"])
def test_a_right_table_has_no_differences(family):
    assert list(differences(solved_on_paper(family, 1))) == []


def spoiled(change) -> str:
    table = copy.deepcopy(solved_on_paper("export_job", 1))
    change(table["positions"], table)
    return "\n".join(differences(table))


def test_every_kind_of_mistake_is_noticed():
    table = solved_on_paper("export_job", 1)
    resume = table["moves"][0]
    lost = next(one["id"] for one in table["positions"] if one["lost_because"])
    assert "not the armed state" in spoiled(lambda p, t: p[0]["state"]["arrived"].pop())
    assert "the grade says True" in spoiled(lambda p, t: p[0].update(passes=True))
    assert "leads elsewhere" in spoiled(lambda p, t: p[0]["after"].update({resume: 0}))
    assert "a power cut led" in spoiled(lambda p, t: p[0].update(after_cut=lost))
    assert "counted again" in spoiled(lambda p, t: p[0].update(wins_in=3))
    assert "on paper this wins" in spoiled(lambda p, t: p[0].update(lost_because="so I say"))
    assert "neither won" in spoiled(lambda p, t: p[lost].update(lost_because=None))


def test_the_exit_code_tells_whether_all_is_well(tmp_path, capsys):
    table = solved_on_paper("poison_job", 0)
    (tmp_path / "good.json").write_text(json.dumps(table))
    (tmp_path / "other.json").write_text("{}")
    assert main([str(tmp_path)]) == 0
    table["positions"][0]["passes"] = True
    (tmp_path / "bad.json").write_text(json.dumps(table))
    assert main([str(tmp_path)]) == 1
    assert "poison_job-0" in capsys.readouterr().out
    assert main([]) == 1


def test_the_positions_we_left_open_can_all_be_won_on_paper():
    """What docs/evidence.md says of the four. It is paper: no machine has run these commands."""
    folder = Path(__file__).parent.parent / "results" / "tables"
    found = {
        name: list(undecided(json.loads((folder / f"{name}.json").read_text())))
        for name in ("held_lock-0", "held_lock-1")
    }
    assert [len(one.split("; ")[1:]) for some in found.values() for one in some] == [3, 4, 3, 4]
    assert all("on paper this wins" in one for some in found.values() for one in some)
    way = "svc restart goods-in; db end offers; imports run 5336"
    assert found["held_lock-1"][0] == f"position 18: left open; on paper this wins: {way}"
