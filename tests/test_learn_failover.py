"""Check the recorded three-machine runs against the full incident and each other."""

import json
from pathlib import Path

import pytest

from scripts.compare_failover import compare_start
from turning_point.learn import Learned
from turning_point.solve import Table

RESULTS = Path(__file__).parents[1] / "results"


def recorded(suffix: str = "") -> Learned:
    path = RESULTS / "learned" / f"failover-counts{suffix}.json"
    return Learned.from_dict(json.loads(path.read_text()))


def test_both_runs_find_the_same_hidden_pair_from_counts() -> None:
    first, repeat = recorded(), recorded("-repeat")
    full = Table.from_dict(json.loads((RESULTS / "failover/table.json").read_text()))
    for result in (first, repeat):
        assert compare_start(result, full)
        assert result.table.positions == first.table.positions
        assert result.witnesses == first.witnesses
        assert result.access == first.access
        assert result.certificate["conflicts"] == result.certificate["failed"] == 0
    promote, stop, restart, shop, wait = first.table.moves
    start, lost, ready, won = first.table.positions
    for position in first.table.positions:
        assert position.state["primary"] == position.state["standby"] == {}
        assert set(position.state["app"]) == {"confirmed", "found"}
    assert start.state == ready.state and start.passes is ready.passes is False
    assert start.after[wait] == start.id
    assert start.after_cut == start.after[stop] == start.after[restart] == start.after[shop] == ready.id
    assert {pair: word for pair, word in first.witnesses.items() if word} == {(0, 2): (promote,)}
    assert start.after[promote] == lost.id and ready.after[promote] == won.id
    assert lost.state["app"] == {"confirmed": 3, "found": 0} and lost.proven_lost
    assert won.state["app"] == {"confirmed": 3, "found": 3} and won.passes
    assert all(lost.after[move] == lost.after_cut == lost.id for move in first.table.moves)


def test_comparison_rejects_a_changed_verdict_or_repair_and_a_refusal() -> None:
    full = Table.from_dict(json.loads((RESULTS / "failover/table.json").read_text()))
    result = recorded()
    start = result.table.positions[0]
    start.after[result.table.moves[-1]] = start.after[result.table.moves[0]]
    assert not compare_start(result, full)
    result = recorded()
    result.table.positions[0].wins_in = 3
    assert not compare_start(result, full)
    result.certificate["certified"] = False
    with pytest.raises(ValueError, match="no certified answer"):
        compare_start(result, full)
