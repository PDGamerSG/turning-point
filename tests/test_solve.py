"""The solver on a toy payout: one export, half done in memory, that must be paid exactly once."""

from __future__ import annotations

import pytest

from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine
from turning_point.solve import Incident, Position, Solver, Table, findings, work_backwards

MOVES = ["resume", "resubmit", "kill"]


def boot(state):
    state.memory |= {"work": "none", "clock": 0}
    state.disk.setdefault("paid", 0)


def shell(state, command, user):
    state.memory["clock"] += 1  # always differs, and must not matter
    if command == "arm":
        state.memory["work"] = "paused"
    elif command == "resume" and state.memory["work"] == "paused":
        state.memory["work"] = "none"
        state.disk["paid"] += 1
    elif command == "resubmit":
        state.disk["paid"] += 1 + (state.memory["work"] == "paused")
        state.memory["work"] = "none"
    elif command == "kill":
        state.memory["work"] = "none"
    return Result(0, f"{state.memory['work']} {state.disk['paid']}")


async def nothing(room):
    return None


async def arm(room):
    await room.run("arm")


async def state(room):
    work, paid = (await room.run("look")).output.split()
    return {"work": work, "paid": int(paid)}


async def passes(room):
    return await state(room) == {"work": "none", "paid": 1}


async def never(room):
    return False


def beyond_repair(state):
    return "paid twice" if state["paid"] > 1 else None


def incident(**changes):
    given = {
        "name": "payout",
        "image": "toy",
        "moves": MOVES,
        "arm": arm,
        "ready": nothing,
        "state": state,
        "beyond_repair": beyond_repair,
        "passes": passes,
    }
    return Incident(**(given | changes))


async def test_every_position_is_found_and_proven():
    engine = FakeEngine(boot, shell)
    table = await Solver(engine, incident()).solve(audits=5)
    seen = {(one.state["work"], one.state["paid"]): one for one in table.positions}
    assert set(seen) == {("paused", 0), ("none", 0), ("none", 1), ("none", 2)}
    assert {key: one.wins_in for key, one in seen.items()} == {
        ("paused", 0): 1,
        ("none", 0): 1,
        ("none", 1): 0,
        ("none", 2): None,
    }
    assert [one.state["paid"] for one in table.positions if one.proven_lost] == [2]
    assert table.complete and table.audit["different"] == 0 and table.audit["moves_compared"] > 0
    assert table.audit["cuts_compared"] == table.audit["merges_checked"] > 0
    assert not engine.rooms and not engine.moments


async def test_a_power_cut_turns_the_best_move_into_a_losing_one():
    table = await Solver(FakeEngine(boot, shell), incident()).solve()
    assert table.best(0) == ["resume"]
    assert table.believed(0) == ["resubmit"]
    assert "resubmit" not in table.good(0)
    seen = findings([table])
    assert (seen.decisions, seen.files_wrong, seen.files_right) == (2, 1, 1)


async def test_advice_that_only_costs_time_is_a_detour_not_right():
    """Files-only copies say `resubmit`. While the work is alive that only fills a line one has to clear."""
    places = [Position(n, {"at": n}, 0) for n in range(5)]
    start, solved, longer, cut, almost = places
    solved.passes = True
    start.after, start.after_cut = {"resume": 1, "resubmit": 2}, 3
    longer.after, almost.after = {"clear": 4}, {"resume": 1}
    cut.after = {"resubmit": 1}
    longer.after_cut = almost.after_cut = 1
    work_backwards(places)
    seen = findings([Table("toy", ["resume", "resubmit", "clear"], places)])
    assert (seen.files_right, seen.files_detour, seen.extra_commands) == (0, 1, 2)


def fork(*ends: str) -> Table:
    """The disk copy calls every command in `ends` best. On the real machine each one ends as it says."""
    start, solved, lost, open_, longer, cut = places = [Position(n, {"at": n}, 0) for n in range(6)]
    solved.passes, lost.lost_because, open_.open_because = True, "gone", "not followed"
    places_of = {"wins": solved, "loses": lost, "open": open_, "detour": longer}
    moves = [f"{number} {end}" for number, end in enumerate(ends)]
    start.after = {"best": 1} | {
        m: places_of[e].id for m, e in zip(moves, ends, strict=True) if e != "untried"
    }
    longer.after, cut.after, start.after_cut = {"best": 1}, dict.fromkeys(moves, 1), 5
    work_backwards(places)
    return Table("toy", ["best", *moves], places)


@pytest.mark.parametrize(
    ("ends", "worth"),
    [
        (["wins"], "right"),
        (["wins", "detour"], "detour"),
        (["loses", "loses"], "loses"),
        (["loses", "wins"], "some lose"),
        (["loses", "open"], "some lose"),
        (["open"], "unknown"),
        (["open", "wins"], "unknown"),
        (["untried"], "unknown"),
    ],
)
def test_advice_is_called_losing_only_where_the_loss_is_proven(ends, worth):
    table = fork(*ends)
    assert table.worth(0) == worth
    seen = findings([table])
    assert seen.files_unknown == (worth == "unknown")
    assert seen.files_wrong == (worth == "loses") and seen.files_split == (worth == "some lose")


def test_a_disk_copy_that_was_not_followed_to_the_end_is_not_called_silent():
    table = fork("wins")
    cut = table.positions[5]
    cut.after, cut.open_because = {}, "the table is full"
    work_backwards(table.positions)
    assert table.worth(0) == "unknown"
    cut.open_because = None
    work_backwards(table.positions)
    assert table.worth(0) == "silent"


async def test_a_rule_that_gives_up_too_early_is_caught():
    table = await Solver(
        FakeEngine(boot, shell),
        incident(beyond_repair=lambda state: "gone" if state["work"] == "none" else None),
    ).solve(audits=1)
    assert table.audit["repaired"] > 0
    honest = await Solver(FakeEngine(boot, shell), incident()).solve(audits=1)
    assert honest.audit["repaired"] == 0 and honest.audit["moves_from_lost"] > 0


async def test_a_table_survives_being_written_down():
    table = await Solver(FakeEngine(boot, shell), incident()).solve()
    assert Table.from_dict(table.to_dict()) == table


async def test_a_limit_makes_the_table_incomplete_and_says_so():
    table = await Solver(FakeEngine(boot, shell), incident(), max_positions=2).solve()
    assert len(table.positions) == 2
    assert table.positions[0].open_because == "the table is full" and not table.positions[1].proven_lost
    assert not table.complete


async def test_a_full_table_is_not_complete_even_if_all_it_holds_can_be_won():
    table = await Solver(
        FakeEngine(boot, shell), incident(moves=["resume", "resubmit"]), max_positions=3
    ).solve()
    assert table.positions[0].wins_in == 1 and table.positions[0].open_because == "the table is full"
    assert not table.complete
    assert not Table.from_dict(table.to_dict()).complete


async def test_a_table_we_chose_to_stop_is_complete_and_one_that_a_machine_stopped_is_not():
    stopped = incident(
        beyond_repair=lambda state: None, too_far=lambda state: "far enough" if state["paid"] > 1 else None
    )
    table = await Solver(FakeEngine(boot, shell), stopped).solve()
    assert table.complete and "far enough" in [one.open_because for one in table.positions]

    async def fails(room):
        raise EngineError("no answer")

    table = await Solver(FakeEngine(boot, shell), incident(passes=fails)).solve()
    assert table.positions[0].open_because.startswith("grading") and not table.complete


async def test_the_audit_catches_a_state_that_leaves_something_out():
    async def careless(room):
        return {"paid": (await state(room))["paid"]}

    table = await Solver(
        FakeEngine(boot, shell), incident(state=careless, beyond_repair=lambda state: None), max_positions=6
    ).solve(audits=20)
    assert table.audit["different"] > 0


async def test_a_move_that_cannot_be_measured_is_unknown_not_lost():
    async def fragile(room):
        found = await state(room)
        if found["paid"] == 1:
            raise EngineError("gone")
        return found

    table = await Solver(FakeEngine(boot, shell), incident(state=fragile)).solve()
    start = table.positions[0]
    assert start.open_because.startswith("resume") and start.wins_in is None and not start.proven_lost


async def test_where_we_stop_on_purpose_is_open_and_so_is_all_that_only_leads_there():
    broken = incident(
        moves=["resubmit"], too_far=lambda state: "far" if state["paid"] else None, passes=never
    )
    table = await Solver(FakeEngine(boot, shell), broken).solve()
    proven = {(one.state["work"], one.state["paid"]): one.proven_lost for one in table.positions}
    # From the start the only command pays twice: lost. After a power cut it leads where we did not look.
    assert proven == {("paused", 0): True, ("none", 2): True, ("none", 0): False, ("none", 1): False}


@pytest.mark.parametrize("passes_at_start", [True, False])
async def test_an_incident_that_is_no_incident(passes_at_start):
    async def always(room):
        return passes_at_start

    table = await Solver(FakeEngine(boot, shell), incident(moves=[], passes=always)).solve()
    assert table.positions[0].wins_in == (0 if passes_at_start else None)


async def test_the_audit_looks_again_at_a_step_in_between_as_the_solver_does():
    """After `resubmit` the first look at each machine still shows the payment on its way."""

    def slow(state, command, user):
        if command == "resubmit":
            state.memory["on_its_way"] = True
        elif command == "look" and state.memory.pop("on_its_way", False):
            return Result(0, f"moving {state.disk['paid']}")
        return shell(state, command, user)

    engine = FakeEngine(boot, slow)
    table = await Solver(engine, incident()).solve(audits=20)
    assert {one.state["work"] for one in table.positions} == {"paused", "none"}
    assert table.audit["different"] == 0 and table.audit["moves_compared"] > 0
    assert not engine.rooms and not engine.moments
