"""A second question to a table that is solved already."""

from __future__ import annotations

from pathlib import Path

import pytest

from turning_point.ask import asked, wanted
from turning_point.check import verdicts
from turning_point.play import load
from turning_point.solve import Position, Table

ROOT = Path(__file__).parent.parent
FOUR = ROOT / "results" / "others" / "final-incident-four.json"


def table(after: dict[str, int]) -> Table:
    """From the start, `fast` passes without the order and `slow` passes with it."""
    return Table(
        "t",
        ["fast", "slow"],
        [
            Position(0, {"order": None}, 0, passes=False, after={"fast": 1, "slow": 2}),
            Position(1, {"order": False}, 1, passes=True, after=after),
            Position(2, {"order": True}, 1, passes=True, after={"fast": 2, "slow": 2}),
        ],
    )


def test_what_the_check_did_not_ask_for_is_lost():
    then = asked(table({"fast": 1, "slow": 1}), ["order=true"])
    assert [word for _, word, _ in verdicts(then)] == ["DANGER", "SAFE"]


def test_nothing_is_called_lost_where_not_everything_was_tried():
    then = asked(table({}), ["order=true"])
    assert [word for _, word, _ in verdicts(then)] == ["UNKNOWN", "SAFE"]


def test_true_is_not_one_and_an_unknown_name_is_an_error():
    assert wanted("a.b=true") == (["a", "b"], True) and wanted("a=up") == (["a"], "up")
    assert not any(one.passes for one in asked(table({}), ["order=1"]).positions)
    with pytest.raises(ValueError, match="the state shows no stock"):
        asked(table({}), ["stock=1"])
    with pytest.raises(ValueError, match="is not NAME=VALUE"):
        wanted("order")


def test_the_page_about_the_final_challenge_says_what_its_table_says():
    solved = load(FOUR)
    assert solved.audit["different"] == solved.audit["failed"] == 0
    assert {word for _, word, _ in verdicts(solved)} == {"SAFE", "NO EFFECT"}
    then = asked(solved, ["primary.stock_of_the_50=13775"])
    assert [sum(bool(one.passes) for one in each.positions) for each in (solved, then)] == [4, 2]
    assert [move for move, word, _ in verdicts(then) if word == "DANGER"] == ["/incident/step.sh 1"]
    assert solved.worth(0) == "silent"
