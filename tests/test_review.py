"""Faults a reviewer found by reading. Each test failed before its fault was repaired."""

import json

from test_check import FILE, boot, shell, solved

from turning_point.check import incident, read, report, verdicts
from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine
from turning_point.solve import Position, Solver, Table, walk_forwards, work_backwards


async def test_a_merge_through_the_power_cut_is_audited():
    """The state leaves out the live work. So a cut seems to change nothing, and "resume" seems right."""

    def forgetful(state, command, user):
        if command == "state":
            paid = state.disk["paid"]
            return Result(0, json.dumps({"paid": paid, "beyond_repair": "paid twice" if paid > 1 else ""}))
        return shell(state, command, user)

    table = await Solver(FakeEngine(boot, forgetful), incident(read(FILE))).solve(audits=2)
    assert table.positions[0].after_cut == 0
    assert table.audit["cut_merges_checked"] >= 1
    assert table.audit["different"] >= 1


async def test_a_false_or_empty_beyond_repair_is_not_a_loss():
    """The state always prints the key. "undo" takes the second payment back, so the rule was wrong."""

    def with_undo(state, command, user):
        if command == "undo" and state.disk["paid"] > 1:
            state.disk["paid"] = 1
        if command == "state":
            work, paid = state.memory["work"], state.disk["paid"]
            return Result(0, json.dumps({"work": work, "paid": paid, "beyond_repair": paid > 1}))
        return shell(state, command, user)

    file = FILE.replace('"look twice"', '"undo"')
    table = await Solver(FakeEngine(boot, with_undo), incident(read(file))).solve(audits=3)
    assert table.audit["repaired"] >= 1
    assert dict((m, word) for m, word, _ in verdicts(table))["resubmit"] == "UNKNOWN"
    assert "undo" in report(table)


async def test_a_command_that_works_on_its_third_try_is_noticed():
    def stubborn(state, command, user):
        if command == "look twice":
            state.memory["tries"] = state.memory.get("tries", 0) + 1
            if state.memory["tries"] == 3:
                state.memory["work"], state.disk["paid"] = "none", 1
        return shell(state, command, user)

    file = FILE.replace('"resume", "resubmit", ', "")
    table = await Solver(FakeEngine(boot, stubborn), incident(read(file))).solve(audits=6)
    assert not table.positions[0].proven_lost
    assert table.audit["different"] >= 1


async def test_danger_states_its_limit():
    text = report(await solved())
    assert "DANGER" in text
    assert "one command deep" in text


def test_advice_that_could_not_be_tried_on_the_live_copy():
    places = [Position(n, {"at": n}, 0) for n in range(3)]
    places[1].passes = True
    places[0].after, places[0].after_cut, places[0].open_because = {"a": 1}, 2, "b: never settled"
    places[2].after = {"b": 1}
    work_backwards(places)
    text = report(Table("open", ["a", "b"], places))
    assert "would recommend: b. Here it could not be tried" in text


def test_a_way_out_is_not_called_shortest_when_a_shorter_one_may_exist():
    places = [Position(n, {"at": n}, n) for n in range(3)]
    places[2].passes = True
    places[0].after, places[1].after = {"a": 1}, {"a": 2}
    places[0].open_because = "b: never settled"
    work_backwards(places)
    text = report(Table("open", ["a", "b"], places))
    assert "Shortest way out:" not in text
    assert "A way out: a, then a" in text


async def test_audits_that_all_fail_do_not_look_clean():
    class Breaks(FakeEngine):
        auditing = False

        async def open(self, moment, *, keep="whole"):
            if self.auditing:
                raise EngineError("no room")
            return await super().open(moment, keep=keep)

    engine = Breaks(boot, shell)
    solver = Solver(engine, incident(read(FILE)))
    audit = solver._audit

    async def then_break(*given):
        engine.auditing = True
        await audit(*given)

    solver._audit = then_break
    table = await solver.solve(audits=3)
    assert table.audit["merges_checked"] == 0
    assert table.audit["failed"] > 0


def test_what_needs_a_cut_is_worked_out_from_the_finished_table():
    """While solving, 1 was first met through a cut. 2 was found from it before the way without a cut was."""
    places = [Position(0, {}, 0), Position(1, {}, 1), Position(2, {}, 2, needs_cut=True)]
    places.append(Position(3, {}, 1))
    places[0].after, places[0].after_cut, places[1].after = {"a": 1}, 3, {"b": 2}
    walk_forwards(places)
    assert [one.needs_cut for one in places] == [False, False, False, True]
    assert [one.depth for one in places] == [0, 1, 2, 1]


async def test_verdicts_do_not_promise_more_than_was_tried():
    rows = {move: why for move, _, why in verdicts(await solved())}
    assert "these commands" in rows["resubmit"]
