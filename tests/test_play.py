"""Reading a solved table, and opening a position again. The machine is the toy payout of test_solve."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from test_solve import boot, incident, nothing, shell

from turning_point import play
from turning_point.engine.fake import FakeEngine
from turning_point.play import Advice, Strayed
from turning_point.solve import Position, Solver, Table, findings, work_backwards


def room_state(line=(), received=(), claims=True, postgres=True):
    memory = {"line": list(line)} if claims else {}
    return {
        "services": {"claims": {"runs": claims, **memory}, "postgres": {"runs": postgres}},
        "rows": {},
        "arrived": [{"id": ident, "rows": 3, "times": count} for ident, count in received],
    }


PAUSED = {"request": 8, "row": 2, "paused": True, "sent": False, "stop_at": None}


def small() -> Table:
    """A live payout: resuming wins, sending it again pays twice, and a power cut turns that round."""
    twice = "the partner has already received 8 more than once"
    positions = [
        Position(
            0, room_state([PAUSED], [(7, 1)]), 0, passes=False, after={"again": 2, "resume": 1}, after_cut=3
        ),
        Position(1, room_state([], [(7, 1), (8, 1)]), 1, passes=True, after={"again": 2}, after_cut=1),
        Position(2, room_state([], [(7, 1), (8, 2)]), 1, passes=False, lost_because=twice),
        Position(
            3,
            room_state([], [(7, 1)]),
            1,
            passes=False,
            after={"resume": 3, "again": 1},
            after_cut=3,
            needs_cut=True,
        ),
    ]
    work_backwards(positions)
    audit = {"merges_checked": 1, "moves_compared": 2, "different": 0}
    return Table("export_job-1", ["resume", "again"], positions, machines=9, merged=3, audit=audit)


def test_facts_leave_out_what_is_empty_and_group_what_is_alike():
    lines = play.grouped(play.facts(small().positions[0].state))
    assert lines == [
        "service claims, postgres: running",
        "memory of claims (line): request 8, row 2, paused, not sent",
        "partner received 7: once",
    ]


def test_changes_name_what_is_new_and_what_is_gone():
    table = small()
    assert play.changes(table.positions[0].state, table.positions[2].state) == [
        "partner received 8: twice",
        "gone: memory of claims (line): request 8, row 2, paused, not sent",
    ]
    assert play.changes(table.positions[0].state, table.positions[0].state) == []


def test_a_difference_that_the_short_form_does_not_show_is_still_told():
    before, after = room_state(received=[(7, 1)]), room_state(received=[(7, 1)])
    after["arrived"][0]["rows"] = 4
    assert play.changes(before, after) == ["contents of a record differ"]


def test_rows_of_the_database_are_facts_too():
    state = {"services": {}, "arrived": [], "rows": {"items": [{"sku": "tea", "price": 5}]}}
    assert play.grouped(play.facts(state)) == ["items: tea: price 5"]


def test_a_state_of_somebody_elses_machine_can_be_shown():
    state = {"services": {"web": "up"}, "queue": [3, 4, 5], "locked": True}
    assert play.grouped(play.facts(state)) == ["services: web up", "queue: 3-5", "locked: True"]


def test_numbers_in_a_row_are_written_as_one():
    assert play.spans(["7", "8", "9", "12", "13"]) == ["7-9", "12", "13"]
    assert play.spans(["tea", "8"]) == ["tea", "8"]
    assert play.plain([{"id": 1, "value": 5}, {"id": 2, "value": 5}, {"id": 3, "value": 5}]) == "1-3"


def test_the_way_to_a_position_uses_a_power_cut_only_where_it_must():
    table = small()
    assert play.way(table, 0) == []
    assert play.way(table, 2) == [("again", 2)]
    assert play.written(play.way(table, 3)) == play.POWER_CUT
    table.positions[3].after["other"] = 0
    with pytest.raises(ValueError, match="position 9"):
        play.way(table, 9)


def test_verdicts():
    table = small()
    assert [play.verdict(table, at) for at in range(4)] == [
        "won in 1",
        "SOLVED",
        "PROVEN LOST: the partner has already received 8 more than once",
        "won in 1",
    ]
    table.positions[2].lost_because = None
    assert "none leads to a position that can be won" in play.verdict(table, 2)
    table.positions[2].proven_lost = False
    assert play.verdict(table, 2).startswith("OPEN: it only leads")
    table.positions[2].open_because = "the table is full"
    assert play.verdict(table, 2) == "OPEN: the table is full"


def test_what_files_only_copies_say_and_what_it_is_worth():
    table = small()
    assert play.advice(table, 0) == Advice("loses", ("again",))
    assert play.advice(table, 1) == Advice("right")
    assert play.advice(table, 2) is None
    assert play.advice(table, 3) == Advice("right", ("again",))
    assert "LOSES" in play.advised(table, 0)
    table.positions[0].after_cut = 1
    assert play.advice(table, 0) == Advice("too early") and "TOO EARLY" in play.advised(table, 0)
    table.positions[0].after_cut = 2
    assert play.advice(table, 0) == Advice("silent") and "WRONG" in play.advised(table, 0)


def test_advice_that_does_nothing_is_not_praised():
    table = small()
    table.positions[0].after["again"] = 0
    assert play.advice(table, 0).worth == "detour"
    assert "changes nothing" in play.advised(table, 0)


def test_advice_that_leads_to_an_open_position_is_not_called_losing():
    table = small()
    twice = table.positions[2]
    twice.lost_because, twice.open_because = None, "more than 2 runs wait in one line"
    work_backwards(table.positions)
    assert play.advice(table, 0) == Advice("unknown", ("again",))
    assert "NOT KNOWN" in play.advised(table, 0) and "LOSE" not in play.chart(table)
    assert "is not known in 1" in play.tried(table) and "loses in 0" in play.tried(table)
    assert "| ... what files-only advice does is not known | 1 |" in play.solved_page(table)


def test_the_map_marks_where_files_only_advice_loses():
    text = play.chart(small())
    marked = [line for line in text.splitlines() if "<<<" in line]
    assert marked == ["  0  won in 1   <<< files-only advice loses"]
    assert "best       resume -> 1" in text
    assert "loses      again -> 2" in text
    assert "(only after a power cut)" in text
    assert "3 can be won, 1 proven lost, 0 open" in text
    assert "loses in 1" in text and findings([small()]).files_wrong == 1


def test_commands_may_be_named_by_who_recommends_them():
    table = small()
    assert play.chosen(table, 0, ["@files", "@best", "ls"]) == {
        "again": "files-only copies",
        "resume": "the solved table",
        "ls": "",
    }
    assert play.chosen(table, 3, ["@files", "@best"]) == {"again": "files-only copies and the solved table"}
    with pytest.raises(ValueError, match="recommend no command"):
        play.chosen(table, 1, ["@files"])
    with pytest.raises(ValueError, match="no command is best"):
        play.chosen(table, 1, ["@best"])


def test_a_saved_table_is_worked_out_again_on_reading(tmp_path):
    saved = small()
    for one in saved.positions:
        one.wins_in, one.proven_lost = 5, False
    (tmp_path / "table.json").write_text(json.dumps(saved.to_dict()))
    assert play.load(tmp_path / "table.json") == small()


async def toy(**changes):
    engine = FakeEngine(boot, shell)
    return engine, await Solver(engine, incident(**changes)).solve(audits=2)


async def test_every_position_can_be_opened_again():
    without_kill = {"moves": ["resume", "resubmit"]}
    engine, table = await toy(**without_kill)
    for one in table.positions:
        room = await play.reopen(engine, incident(**without_kill), table, one.id)
        assert await incident().state(room) == one.state
        await room.close()
    assert any(one.needs_cut for one in table.positions)
    assert not engine.rooms and not engine.moments


async def test_a_machine_that_is_elsewhere_is_refused():
    engine, table = await toy()
    with pytest.raises(Strayed, match="after arming"):
        await play.reopen(engine, incident(arm=nothing), table, 0)
    with pytest.raises(Strayed, match="other commands"):
        await play.reopen(engine, incident(moves=["resume"]), table, 0)
    assert not engine.rooms


async def test_each_command_gets_its_own_copy_and_the_table_was_right():
    engine, table = await toy()
    room = await play.reopen(engine, incident(), table, 0)
    commands = play.chosen(table, 0, ["@files", "@best", "look"])
    files, best, look = await play.in_copies(engine, incident(), table, 0, room, commands)
    await room.close()
    assert (files.command, files.passes, files.after["paid"]) == ("resubmit", False, 2)
    assert (best.command, best.passes, best.after["paid"]) == ("resume", True, 1)
    assert look.to == 0 and look.expected is None
    assert all(one.agrees(table) for one in (files, best, look))
    assert "PROVEN LOST: paid twice" in play.told(table, files)
    assert "changed    nothing" in play.told(table, look)
    assert not engine.rooms and not engine.moments


async def test_a_command_that_acts_differently_from_the_table_is_reported():
    engine, table = await toy()
    room = await play.reopen(engine, incident(), table, 0)
    table.positions[0].after["resume"] = 0
    (seen,) = await play.in_copies(engine, incident(), table, 0, room, {"resume": ""})
    assert not seen.agrees(table) and "DIFFERS" in play.told(table, seen)
    assert "| NO |" in play.opened_page(table, 0, [seen])


async def test_a_state_outside_the_table_has_no_verdict():
    engine, table = await toy()
    room = await play.reopen(engine, incident(), table, 0)
    table.positions = table.positions[:1]
    (seen,) = await play.in_copies(engine, incident(), table, 0, room, {"resume": ""})
    assert seen.to is None and "not in the table" in play.told(table, seen)


async def test_solve_then_open_the_start(tmp_path, capsys):
    page = tmp_path / "page.md"
    asked = ["--at", "0", "--then", "@files", "--then", "@best"]
    given = play.options().parse_args([*asked, "--out", str(tmp_path), "--summary", str(page)])
    engine = FakeEngine(boot, shell)
    assert await play.play(given, engine, incident(), None) == 0
    printed = capsys.readouterr().out
    assert "$ resubmit      (recommended by files-only copies)" in printed
    assert "the start" in printed and "does not pass" in printed
    assert play.load(tmp_path / "payout.json").best(0) == ["resume"]
    text = page.read_text()
    assert "| `resume` | the solved table |" in text and "```text" in text


async def test_a_saved_table_is_read_without_virtax(tmp_path, monkeypatch, capsys):
    (tmp_path / "export_job-1.json").write_text(json.dumps(small().to_dict()))
    monkeypatch.setattr(sys, "argv", ["play", "--table", str(tmp_path / "export_job-1.json")])
    monkeypatch.setattr(play, "engine_for", lambda given: pytest.fail("no machine is needed"))
    assert await play.main() == 0
    assert "export_job-1: 4 positions" in capsys.readouterr().out


async def test_a_table_whose_audit_found_a_difference_is_shown_but_ends_with_an_error(
    tmp_path, monkeypatch, capsys
):
    table = small()
    table.audit["different"] = 4
    (tmp_path / "table.json").write_text(json.dumps(table.to_dict()))
    monkeypatch.setattr(sys, "argv", ["play", "--table", str(tmp_path / "table.json")])
    assert await play.main() == 1
    said = capsys.readouterr().out
    assert "4 positions" in said and "Do not trust this table" in said


async def test_a_table_of_somebody_elses_incident_can_be_read_but_not_opened(tmp_path, monkeypatch, capsys):
    table = small()
    table.name = "stuck-queue"
    path = tmp_path / "table.json"
    path.write_text(json.dumps(table.to_dict()))
    monkeypatch.setattr(sys, "argv", ["play", "--table", str(path)])
    assert await play.main() == 0
    monkeypatch.setattr(sys, "argv", ["play", "--table", str(path), "--at", "0", "--image", "x"])
    with pytest.raises(SystemExit):
        await play.main()
    assert "not opened again" in capsys.readouterr().err


def test_a_repaired_lost_position_spoils_the_table():
    table = small()
    assert play.trusted(table) and "lost positions" not in play.effort(table)
    table.audit |= {"lost_checked": 1, "moves_from_lost": 2, "repaired": 1}
    assert not play.trusted(table) and "2 commands from 1 lost positions, 1 repaired one" in play.effort(
        table
    )


def test_cells_cannot_break_a_table():
    assert play.cell("a | b\nc") == "a \\| b c"


def test_a_solved_position_says_stop_and_not_what_would_change_nothing():
    """docs/evidence.md shows this line. The tool once listed every idle command in its place."""
    table = play.load(Path(__file__).parent.parent / "results" / "tables" / "export_job-1.json")
    assert play.advised(table, 2) == "solved, stop here. Right"
    page = (Path(__file__).parent.parent / "docs" / "evidence.md").read_text()
    shown = page.split("```text\nexport_job-1:", 1)[1].split("```", 1)[0].split("\n\n")[1:]
    for block in shown:
        at = int(block.split()[0])
        assert block.rstrip() == "\n".join(play.position(table, at)).rstrip()
