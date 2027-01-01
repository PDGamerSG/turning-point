"""A machine whose state hides a counter. Two copies can look alike and act differently."""

import json
import random
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_solve import incident, nothing

from turning_point import check, play
from turning_point.check import report, shortest, verdicts
from turning_point.engine import Result
from turning_point.engine.fake import FakeEngine
from turning_point.solve import Solver

START, FIRST, SECOND, WIN, LOSS = (0, 0), (1, 0), (1, 1), (2, 0), (3, 0)
WAYS = {(START, "left"): FIRST, (START, "right"): SECOND}


def machine(edges, wins, **options):
    def step(state, move):
        here = state.disk["here"]
        state.disk["here"] = edges.get((here, move), here)

    def boot(state):
        if "here" in state.disk:
            step(state, None)
        else:
            state.disk["here"] = START

    def shell(state, command, user):
        step(state, command)
        return Result(0, "")

    async def look(room):
        return {"place": room.state.disk["here"][0]}

    async def passes(room):
        return room.state.disk["here"] in wins

    moves = list(dict.fromkeys(move for _, move in edges if move))
    options.setdefault("beyond_repair", lambda _: None)
    broken = incident(moves=moves, arm=nothing, state=look, passes=passes, **options)
    return Solver(FakeEngine(boot, shell), broken)


def answers(table):
    return {move: word for move, word, _ in verdicts(table)}


@pytest.mark.parametrize("win", [FIRST, SECOND])
@pytest.mark.parametrize("stop", [None, "too_far", "beyond_repair"])
async def test_a_disputed_grade_cannot_prove_a_win_or_a_loss(win, stop):
    options = {stop: lambda state: "stop here" if state["place"] == 1 else None} if stop else {}
    table = await machine(WAYS, {win}, **options).solve(audits=100)
    here = table.positions[1]
    assert here.open_because and "right" in here.open_because
    assert "passes" in here.open_because and "fails" in here.open_because
    assert here.passes is None and not here.lost_because
    if stop == "too_far":
        assert "stop here" in here.open_because
    assert all(one.wins_in is None and not one.proven_lost for one in table.positions)
    assert answers(table) == {"left": "UNKNOWN", "right": "UNKNOWN"}


@pytest.mark.parametrize("move", ["finish", None])
@pytest.mark.parametrize("already_won", [False, True])
async def test_only_an_agreed_pass_survives_a_different_move_or_cut(move, already_won, tmp_path):
    edges = WAYS | {(FIRST, move): WIN, (SECOND, move): LOSS, (START, "break"): LOSS}
    wins = {WIN, FIRST, SECOND} if already_won else {WIN}
    table = await machine(edges, wins).solve(audits=100)
    path = tmp_path / "saved.json"
    path.write_text(json.dumps(table.to_dict()))
    for result in (table, play.load(path)):
        here = result.positions[1]
        assert here.open_because and not result.complete
        assert here.wins_in == (0 if already_won else None) and not here.proven_lost
        assert answers(result)["left"] == ("SAFE" if already_won else "UNKNOWN")
        assert not result.best(1)
        text = report(result)
        assert "position 1" in text and "right" in text and (move or "power cut") in text
        assert f"position {result.positions[0].after['break']}" in text
        assert f"position {here.after.get(move, here.after_cut)}" in text
        assert "made before" not in play.solved_page(result)


async def test_a_power_cut_into_the_start_with_a_hidden_counter():
    edges = {(START, None): (0, 1), (START, "fix"): WIN, ((0, 1), "fix"): LOSS}
    table = await machine(edges, {WIN}).solve(audits=100)
    assert answers(table) == {"fix": "UNKNOWN"}
    assert not table.good(0) and not table.believed(0) and not shortest(table)
    assert "position 0" in report(table) and "power cut" in report(table) and "fix" in report(table)


@pytest.mark.parametrize("last", [WIN, (0, 3)])
async def test_third_try_changes_the_state_or_only_the_grade(last):
    edges = {(START, "try"): (0, 1), ((0, 1), "try"): (0, 2), ((0, 2), "try"): last}
    table = await machine(edges, {last}).solve(audits=100)
    assert answers(table) == {"try": "UNKNOWN"}
    assert not table.positions[0].proven_lost
    assert "3" in table.positions[0].open_because and "try" in table.positions[0].open_because
    assert "passes" in report(table) and "fails" in report(table)


@pytest.mark.parametrize("first_wins", [True, False])
async def test_doubt_propagates_through_a_cycle_but_an_independent_proof_stands(first_wins):
    middle = (4, 0)
    edges = {
        (START, "via"): middle,
        (START, "fix"): WIN,
        (START, "break"): LOSS,
        (middle, "go"): FIRST,
        (middle, "again"): SECOND,
        (FIRST, "back"): middle,
        (SECOND, "back"): middle,
        (FIRST, "end"): WIN if first_wins else LOSS,
        (SECOND, "end"): LOSS if first_wins else WIN,
    }
    table = await machine(edges, {WIN}).solve(audits=100)
    assert answers(table)["via"] == "UNKNOWN"
    assert answers(table)["fix"] == "SAFE" and answers(table)["break"] == "DANGER"
    assert shortest(table) == ["fix"]


async def test_a_longer_way_out_still_wins_when_the_shortcut_is_refused():
    middle = (4, 0)
    edges = WAYS | {(START, "detour"): middle, (middle, "finish"): WIN}
    table = await machine(edges, {FIRST, WIN}).solve(audits=100)
    assert shortest(table) == ["detour", "finish"]
    assert answers(table)["left"] == answers(table)["right"] == "UNKNOWN"


def test_only_old_pages_with_differences_warn_about_the_old_verdicts():
    folder = Path(__file__).parents[1] / "results/others/course"
    for lab in ("01", "02"):
        table = play.load(folder / f"{lab}.json")
        assert ("made before" in play.solved_page(table)) == (lab == "02")
        assert ("made before" in play.opened_page(table, 0, [])) == (lab == "02")
        assert ("made before" in report(table)) == (lab == "02")


async def test_strict_rejects_the_table_and_prints_the_failed_comparison(tmp_path, monkeypatch, capsys):
    solver = machine(WAYS, {FIRST})
    solver.engine.reach = lambda: nothing(None)
    client = SimpleNamespace(Shape=lambda **kw: None, VirtaxEngine=lambda *args, **kw: solver.engine)
    monkeypatch.setitem(sys.modules, "turning_point.engine.virtax", client)
    monkeypatch.setattr(check, "_end_politely", lambda: None)
    monkeypatch.setattr(check, "incident", lambda *args: solver.incident)
    book = tmp_path / "book.toml"
    book.write_text('name="toy"\nimage="toy"\nmoves=["left","right"]\nstate="look"\npasses="grade"')
    monkeypatch.setattr(sys, "argv", ["check", str(book), "--strict", "--audits", "100"])
    assert await check.main() == 2
    text = capsys.readouterr().out
    assert "position 1" in text and "UNKNOWN" in text and "right" in text and "fails" in text


def can_win(node, edges, moves, wins):
    visited, todo = set(), [node]
    while todo:
        at = todo.pop()
        if at in wins:
            return True
        if at not in visited:
            visited.add(at)
            todo.extend(edges[at, move] for move in moves)
    return False


async def test_random_graphs_against_reachability_with_the_counter_visible():
    dice = random.Random(94)
    seen = set()
    for _ in range(100):
        nodes = [START, FIRST, SECOND, WIN, LOSS, *((i, 0) for i in range(4, dice.randrange(5, 9)))]
        moves = ["left", "right", "a", "b"]
        edges = {(node, move): dice.choice(nodes) for node in nodes for move in moves} | WAYS
        for move in moves:
            edges[LOSS, move] = LOSS
            if dice.randrange(2):
                edges[SECOND, move] = LOSS
        wins = {WIN} | {node for node in nodes if node != LOSS and dice.randrange(6) == 0}
        table = await machine(edges, wins).solve(audits=100)
        if not table.audit["different"]:
            continue

        before = await machine(edges, wins).solve()
        for old, new in zip(before.positions, table.positions, strict=True):
            if new.wins_in is not None:
                assert old.wins_in is not None and old.wins_in <= new.wins_in
            assert not new.proven_lost or old.proven_lost

        for move, word in answers(table).items():
            seen.add(word)
            if word == "SAFE":
                assert can_win(edges[START, move], edges, moves, wins)
            if word == "DANGER":
                assert can_win(START, edges, moves, wins) and not can_win(
                    edges[START, move], edges, moves, wins
                )
    assert {"SAFE", "DANGER", "UNKNOWN"} <= seen


@pytest.mark.parametrize("fails", ["left", "right"])
async def test_disputed_grade_reports_the_failed_checks_last_line(fails):
    def shell(state, command, user):
        if command == "look":
            return Result(0, json.dumps({"started": "way" in state.disk}))
        if command == "grade":
            way = state.disk.get("way", "start")
            return Result(int(way in (fails, "start")), f"details\nlast line from {way}\n\n")
        state.disk.setdefault("way", command)
        return Result(0, "")

    given = dict(name="toy", moves=["left", "right"], state="look", passes="grade", quiet_seconds=0)
    table = await Solver(FakeEngine(lambda _: None, shell), check.incident(given)).solve(audits=100)
    text = report(table)
    assert f"last line from {fails}" in text
    assert "details" not in text and "last line from start" not in text
    assert answers(table) == {"left": "UNKNOWN", "right": "UNKNOWN"}
