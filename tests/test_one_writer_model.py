"""Compare the replay to the hand table, including cuts after a repair and after a loss."""

import json
from pathlib import Path

import pytest

from scripts.model_one_writer import MOVES, PROMOTE, SOURCE, STOP, replay
from turning_point import check

PREDICTION = Path(__file__).parents[1] / "results/learned/one-writer/prediction.json"
# Promote, stop, restart primary, restart shop, wait, cut.
HAND = {"H": "LSUUHU", "U": "TSUUUU", "S": "WSUSSU", "L": "LLLLLL", "T": "TWTTTT", "W": "WWTWWT"}


@pytest.mark.parametrize("kind", ["kept", "restarted"])
async def test_all_edges_of_the_prediction(kind: str) -> None:
    predicted = json.loads(PREDICTION.read_text())
    expected = predicted[kind]
    kept = kind == "kept"
    answer = await replay(kept)
    cert, table = answer.certificate, answer.table
    assert cert["certified"] and not cert["conflicts"] and not cert["failed"]
    assert cert["states"] == expected["rows"] == len(table.positions)
    assert cert["sequences"] == expected["sequences"]
    assert cert["machines"] == expected["machines"] == 3 * expected["groups"]
    assert cert["extra"] == predicted["extra"] and cert["repeats"] == predicted["repeats"]
    rows = {"H" if kept else "U": 0}
    pending = list(rows)
    while pending:
        key = pending.pop()
        row = table.positions[rows[key]]
        assert row.state == {} and row.passes is (key == "W")
        edges = [row.after[move] for move in MOVES] + [row.after_cut]
        for name, target in zip(HAND[key], edges, strict=True):
            if name not in rows:
                rows[name] = target
                pending.append(name)
            assert rows[name] == target
    assert set(rows.values()) == set(range(expected["rows"]))
    names = check.read(SOURCE.read_text())["names"]
    start = table.positions[0]
    assert start.passes is predicted["start"] is False
    singles = {names[m]: table.positions[i].passes for m, i in start.after.items()}
    singles["power cut"] = table.positions[start.after_cut].passes
    assert singles == predicted["singles"] and not any(singles.values())
    assert check.verdicts(table)[0][:2] == (PROMOTE, expected["promotion"])
    assert check.shortest(table) == ([STOP, PROMOTE] if kept else [PROMOTE, STOP])
    promoted, stopped = (table.positions[start.after[m]] for m in (PROMOTE, STOP))
    assert table.positions[promoted.after[STOP]].passes is expected["promote_then_stop"] is not kept
    assert table.positions[stopped.after[PROMOTE]].passes is expected["stop_then_promote"] is True
    if kept:
        assert answer.witnesses[0, rows["U"]] == (PROMOTE, STOP)
        assert promoted.proven_lost
    else:
        assert promoted.wins_in == 1
