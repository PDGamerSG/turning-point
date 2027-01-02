"""Check each opening and the claims on the page using only the published files."""

import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest

from scripts.model_one_writer import replay
from turning_point import check
from turning_point.learn import Learned, compare

ROOT = Path(__file__).parents[1]
RESULTS = ROOT / "results/learned/one-writer"
PREDICTION = json.loads((RESULTS / "prediction.json").read_text())
SOURCE = check.read((ROOT / "incidents/failover/incident-thin.toml").read_text())
PROMOTE, STOP = SOURCE["moves"][:2]
ORDERS = {"promote_then_stop": (PROMOTE, STOP), "stop_then_promote": (STOP, PROMOTE)}
TRIALS = sorted(set(RESULTS.glob("*.json")) - {RESULTS / "prediction.json"})


def check_order(record: dict, kind: str) -> None:
    stop_first = record["name"] == "stop_then_promote"
    assert record["stop_first"] is stop_first
    assert record["server"] == "standby" and not record["recovery"]
    assert record["confirmed"] == PREDICTION["orders"] and not record["waiting"]
    passes = PREDICTION[kind][record["name"]]
    assert record["found"] == (PREDICTION["orders"] if passes else [])
    assert record["passes"] is passes
    assert record["code"] == int(not passes)
    assert "[primary] stopped" in record["output"] and "[standby] writable" in record["output"]
    assert f"[app] shop exit {int(not passes)}" in record["output"]


@pytest.mark.parametrize("path", TRIALS)
def test_opening_and_grades(path: Path) -> None:
    run = json.loads(path.read_text())
    assert run["passed"] and run["stage"] == "complete" and run["inventory_unchanged"]
    plan = run["plan"]
    data = json.dumps([plan, run["salt"]], sort_keys=True).encode()
    assert hashlib.sha256(data).hexdigest() == run["seal"]
    log = (RESULTS / "logs" / f"{path.stem}.txt").read_text()
    assert log.index(f"SHA-256 {run['seal']}") < log.index("Learning A") < log.index("Learning B")
    assert log.index("Learning B") < log.index(f"Opening {plan} {run['salt']}")
    assert sorted(plan["slots"]) == sorted(plan["draw"]) == ["A", "B"]
    assert sorted(plan["draw"].values()) == ["kept", "restarted"]
    assert list(run["preliminary"]) == plan["slots"]
    assert run["sealed"] < run["preliminary_passed"] < run["opened"] < run["verified"] < run["finished"]
    left, right = (run["answers"][s] for s in ("A", "B"))
    assert left["pid"] != right["pid"] and left["saved"] < right["started"]
    book = check.read(run["runbook"])
    assert not {"image", "arm", "probe"} & book.keys() and book["state"] == "false"
    assert book["moves"] == SOURCE["moves"] and book["settled"] == SOURCE["settled"]
    assert book["passes"] == (ROOT / "incidents/one-writer/passes.sh").read_text()
    machines = set()
    for slot, kind in plan["draw"].items():
        original, fresh = run["originals"][slot], run["fresh"][kind]
        assert fresh.keys() == ORDERS.keys()
        for group in [original, *fresh.values()]:
            assert set(group["ids"]) == {"primary", "standby", "app"}
            machines.update(group["ids"].values())
            assert run["sealed"] < group["started"] < group["logging"] < group["armed"]
            shop = group["shop"]
            assert shop["waiting"] == 3 and not shop["confirmed"] and not shop["open"]
            assert shop["connected_to"] == ("primary" if kind == "kept" else None)
            if kind == "restarted":
                assert group["logging"] < group["restarted"] < group["armed"]
            else:
                assert "restarted" not in group
        assert original["before"] == original["after"]
        assert original["before"].keys() == original["ids"].keys()
        assert all(item["running"] and item["commands"] > 0 for item in original["after"].values())
        answer = run["answers"][slot]
        assert run["preliminary_passed"] <= answer["started"] < answer["saved"] < run["opened"]
        learned = Learned.from_dict(answer)
        cert, table = learned.certificate, learned.table
        assert cert["certified"] and not cert["why_not"] and not cert["conflicts"]
        assert cert["extra"] == PREDICTION["extra"] and cert["repeats"] == PREDICTION["repeats"]
        assert cert["machines"] == table.machines
        assert cert["states"] == len(table.positions) == PREDICTION[kind]["rows"]
        assert table.complete and all(row.state == {} for row in table.positions)
        assert answer["verdicts"] == {m: v for m, v, _ in check.verdicts(table)}
        assert answer["verdicts"][PROMOTE] == PREDICTION[kind]["promotion"]
        start = table.positions[0]
        assert start.passes is False and start.wins_in == 2
        singles = {SOURCE["names"][m]: table.positions[i].passes for m, i in start.after.items()}
        singles["power cut"] = table.positions[start.after_cut].passes
        assert singles == PREDICTION["singles"] and not any(singles.values())
        promoted = table.positions[start.after[PROMOTE]]
        if kind == "kept":
            assert promoted.proven_lost
            assert learned.witnesses[0, start.after_cut] == (PROMOTE, STOP)
        else:
            assert promoted.wins_in == 1
        tests = run["preliminary"][slot]
        assert [t["name"] for t in tests] == plan["tests"][slot]
        assert Counter(plan["tests"][slot]) == dict.fromkeys([*singles, *ORDERS], 2)
        for test in tests:
            assert original["armed"] < test["at"] < run["preliminary_passed"]
            if test["name"] in ORDERS:
                check_order(test, kind)
            else:
                assert test["code"] == 1 and test["passes"] == singles[test["name"]]
                if test["name"] == "promote the standby":
                    assert "[primary] writable" in test["output"] and "[standby] writable" in test["output"]
        for name, (first, second) in ORDERS.items():
            group = fresh[name]
            record = group["trial"]
            assert run["verified"] < group["started"] < group["armed"] < record["at"] < run["finished"]
            assert record["name"] == name
            check_order(record, kind)
            after = table.positions[start.after[first]]
            assert table.positions[after.after[second]].passes == record["passes"]
    assert len(machines) == 18


def section() -> str:
    page = (ROOT / "docs/learned-states.md").read_text()
    return page.split("## The same test, with exactly one writer\n", 1)[1].split(
        "## Two live clusters that look the same\n", 1
    )[0]


def test_first_timeout_is_not_counted() -> None:
    failed = RESULTS / "failed/53206475163.json"
    run = json.loads(failed.read_text())
    log = failed.with_suffix(".log.txt").read_text()
    assert not run["passed"] and not {"answers", "plan", "salt"} & run.keys()
    assert run["seal"] in log and "Learning A" in log and "exit code 137" in log
    assert log.count("events_kept=30251") == log.count("state_rows=1644") == 2
    assert f"failed/{failed.name}" in section() and "no answer" in section()


def test_page_lists_each_completed_draw_once() -> None:
    page = section()
    seals = set()
    retries = []
    failed = []
    assert [p.stem for p in TRIALS] == ["first", "repeat-1", "repeat-2", "repeat-3"]
    assert "No single command tells the shops apart by this grade" in page
    assert "| Promote then stop | Fail, 0 of 3 on the new server | Pass, 3 of 3 |" in page
    assert "| Stop then promote | Pass, 3 of 3 | Pass, 3 of 3 |" in page
    for path in TRIALS:
        run = json.loads(path.read_text())
        assert run["seal"] not in seals
        seals.add(run["seal"])
        kept, restarted = sorted(run["plan"]["draw"], key=run["plan"]["draw"].get)
        assert kept == "A" and "reverse order untested" in page
        answers = list(run["answers"].values())
        retries.append(sum(a["log"].count("asked again") for a in answers))
        for a in answers:
            assert a["certificate"]["failed"] == a["log"].count("cannot do this in the phase")
            failed += [path.stem] * a["certificate"]["failed"]
        starts = [run["answers"][s]["certificate"]["machines"] for s in (kept, restarted)]
        row = f"| {kept} | {starts[0]:,} | {starts[1]:,} | {run['seconds'] / 60:.1f} |"
        assert page.count(f"{row} [Result](../results/learned/one-writer/{path.name})") == 1
    assert page.count("[Result](../results/learned/one-writer/") == len(TRIALS)
    assert retries == [20, 26, 27, 41] and "20, 26, 27 and 41" in page
    assert failed == ["repeat-1", "repeat-1", "repeat-3"] and "Three grading attempts failed" in page


@pytest.mark.parametrize("kind", ["kept", "restarted"])
async def test_every_reachable_pair_agrees_with_replay(kind: str) -> None:
    model = await replay(kind == "kept")
    for path in TRIALS:
        run = json.loads(path.read_text())
        slot = next(s for s, k in run["plan"]["draw"].items() if k == kind)
        learned = Learned.from_dict(run["answers"][slot])
        comparison = compare(learned.table, model.table)
        assert comparison["verdicts_agree"] == 5 * PREDICTION[kind]["rows"]
        assert comparison["shortest_agree"] == PREDICTION[kind]["rows"]
        assert not comparison["verdicts_differ"] and not comparison["shortest_differ"]
