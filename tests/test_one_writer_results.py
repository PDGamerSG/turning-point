"""Check each opening and the claims on the page using only the published files."""

import hashlib
import json
from collections import Counter
from pathlib import Path

import pytest

from turning_point import check
from turning_point.learn import Learned

ROOT = Path(__file__).parents[1]
RESULTS = ROOT / "results/learned/one-writer"
PREDICTION = json.loads((RESULTS / "prediction.json").read_text())
SOURCE = check.read((ROOT / "incidents/failover/incident-thin.toml").read_text())
PROMOTE, STOP = SOURCE["moves"][:2]
ORDERS = {"promote_then_stop": (PROMOTE, STOP), "stop_then_promote": (STOP, PROMOTE)}
TRIALS = sorted(set(RESULTS.glob("*.json")) - {RESULTS / "prediction.json", RESULTS / "open.json"})
# One more draw than we had announced, with changed code. Checked like the others, never counted.
EXTRA = RESULTS / "extra/53287706055.json"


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


@pytest.mark.parametrize("path", [*TRIALS, EXTRA])
def test_opening_and_grades(path: Path) -> None:
    run = json.loads(path.read_text())
    assert run["passed"] and run["stage"] == "complete" and run["inventory_unchanged"]
    plan = run["plan"]
    data = json.dumps([plan, run["salt"]], sort_keys=True).encode()
    assert hashlib.sha256(data).hexdigest() == run["seal"]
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
    return page.split("## The same test, with exactly one writer\n", 1)[1].split("## Earlier work\n", 1)[0]


def test_first_timeout_is_not_counted() -> None:
    failed = RESULTS / "failed/53206475163.json"
    run = json.loads(failed.read_text())
    log = failed.with_suffix(".log.txt").read_text()
    assert not run["passed"] and not {"answers", "plan", "salt"} & run.keys()
    assert run["seal"] in log and "Learning A" in log and "exit code 137" in log
    assert log.count("events_kept=30251") == log.count("state_rows=1644") == 2
    assert f"failed/{failed.name}" in section() and "no answer" in section()


def test_the_page_gives_the_cost_of_the_first_trial() -> None:
    run = json.loads((RESULTS / "first.json").read_text())
    for slot, kind in run["plan"]["draw"].items():
        cert = run["answers"][slot]["certificate"]
        assert not cert["failed"]
        predicted = PREDICTION[kind]
        costs = f"{predicted['machines']:,} | {cert['machines']:,} | {cert['seconds'] / 60:.0f}"
        row = f"| {predicted['sequences']} | {costs} |"
        assert cert["sequences"] == predicted["sequences"] and row in section()


def test_the_page_gives_the_cost_of_the_repeats_and_their_draw() -> None:
    first, draws = json.loads((RESULTS / "first.json").read_text()), Counter()
    draws[first["plan"]["draw"]["A"]] += 1
    for number in (1, 2, 3, 5, 6, 7, 8):
        run = json.loads((RESULTS / f"repeat-{number}.json").read_text())
        slots = {kind: slot for slot, kind in run["plan"]["draw"].items()}
        draws[run["plan"]["draw"]["A"]] += 1
        if number < 4:
            assert slots["kept"] == "A"
        certs = [run["answers"][slots[kind]]["certificate"] for kind in ("kept", "restarted")]
        cells = [", ".join(f"{cert[key]:,}" for cert in certs) for key in ("sequences", "machines")] + [
            ", ".join(f"{cert['seconds'] / 60:.0f}" for cert in certs),
            ", ".join(str(cert["failed"]) for cert in certs),
        ]
        assert f"repeat-{number}.json) | {' | '.join(cells)} |" in section()
    assert first["plan"]["draw"] == {"A": "kept", "B": "restarted"}
    assert draws == {"kept": 5, "restarted": 3} and len(TRIALS) == 8
    assert "The first four draws came out the same way" in section()
    assert "right in five of the eight" in section()
    earlier = [json.loads(p.read_text()) for p in (ROOT / "results/learned/live").glob("*.json")]
    assert {run["draw"]["A"] for run in earlier if "draw" in run} == {"kept", "restarted"}


def test_the_draw_beyond_the_announced_ones_is_published_and_not_counted() -> None:
    run = json.loads(EXTRA.read_text())
    assert run["plan"]["draw"]["A"] == "kept" and EXTRA not in TRIALS
    starts = [f"{run['answers'][slot]['certificate']['machines']:,}" for slot in "AB"]
    assert f"extra/{EXTRA.name}" in section() and "it is not in the count" in section()
    assert f"with {' and '.join(starts)} starts" in section()


def test_open_runs_are_told_apart_from_trials() -> None:
    runs = json.loads((RESULTS / "open.json").read_text())["runs"]
    good = [run for run in runs if run["outcome"] == "certified"]
    assert len(runs) == 8 and len(good) == 6 and "none of them a trial" in section()
    assert all(run["states"] == PREDICTION[run["shop"]]["rows"] and not run["conflicts"] for run in good)
    assert all(run["rooms"] == 6 and run["pool_gib"] == 48 for run in runs if run not in good)
    log = (RESULTS / "open-stall.log.txt").read_text()
    assert "a disk that exists already waits for room" in log and "waited_ms=150230" in log and "STALL" in log
