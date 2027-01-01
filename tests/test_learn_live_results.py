"""Read the public evidence without relying on the proof script or a Virtax installation."""

import hashlib
import json
from pathlib import Path

import pytest

from turning_point import check
from turning_point.learn import Learned

LIVE = Path(__file__).parents[1] / "results/learned/live"
PROMOTE = "standby: /incident/standby.sh promote"
STOP = "primary: /incident/primary.sh stop"


@pytest.mark.parametrize("path", sorted(set(LIVE.glob("*.json")) - {LIVE / "prediction.json"}))
def test_sealed_live_results(path: Path) -> None:
    run = json.loads(path.read_text())
    predicted = json.loads((LIVE / "prediction.json").read_text())
    assert run["passed"] and run["inventory_unchanged"]
    assert run["sealed"] < run["kill_passed"] < run["opened"] < run["verified"] < run["finished"]
    draw = run["draw"]
    assert set(draw) == {"A", "B"} and set(draw.values()) == {"kept", "restarted"}
    commitment = json.dumps([draw, run["salt"]], sort_keys=True).encode()
    assert hashlib.sha256(commitment).hexdigest() == run["seal"]
    machines = set()
    for slot, kind in draw.items():
        original, fresh = run["originals"][slot], run["fresh"][kind]
        for group in (original, fresh):
            assert set(group["ids"]) == {"primary", "standby", "app"}
            machines.update(group["ids"].values())
            shop = group["shop"]
            assert shop["confirmed"] == 0 and shop["waiting"] == 3 and not shop["open"]
            assert shop["connected_to"] == ("primary" if kind == "kept" else None)
        assert original["before"] == original["after"]
        assert original["before"].keys() == original["ids"].keys()
        assert all(item["running"] and item["commands"] == 0 for item in original["after"].values())
        answer = run["answers"][slot]
        assert run["kill_passed"] <= answer["started"] < answer["saved"] < run["opened"]
        learned = Learned.from_dict(answer)
        cert = learned.certificate
        assert cert["certified"] and not cert["conflicts"] and not cert["why_not"]
        assert cert["extra"] == predicted["extra"] and cert["repeats"] == predicted["repeats"]
        assert cert["machines"] == learned.table.machines
        assert cert["states"] == len(learned.table.positions)
        assert all(row.state == {} for row in learned.table.positions)
        assert not learned.table.positions[0].passes
        assert answer["verdicts"] == {move: word for move, word, _ in check.verdicts(learned.table)}
        assert answer["verdicts"][PROMOTE] == predicted[kind]["promotion"]
        assert check.shortest(learned.table) == ([STOP, PROMOTE] if kind == "kept" else [PROMOTE])
        copies = run["kill"][kind]
        assert [trial["stop_first"] for trial in copies] == [False, False, True, True]
        assert all(original["armed"] < trial["at"] < run["kill_passed"] for trial in copies)
        assert run["verified"] < fresh["started"] < fresh["trial"]["at"] < run["finished"]
        assert not fresh["trial"]["stop_first"]
        for trial in [*copies, fresh["trial"]]:
            assert trial["server"] == "standby" and not trial["recovery"]
            assert trial["confirmed"] == predicted["orders"] and not trial["waiting"]
            assert trial["found"] == (
                predicted["orders"] if trial["stop_first"] or kind == "restarted" else []
            )
    assert len(machines) == 12


def test_the_page_counts_every_draw_once() -> None:
    page = (LIVE.parents[2] / "docs/learned-states.md").read_text()
    seals = set()
    for name in ("first", "repeat-1", "repeat-2", "repeat-3"):
        path = LIVE / f"{name}.json"
        run = json.loads(path.read_text())
        assert run["seal"] not in seals
        seals.add(run["seal"])
        kept, restarted = sorted(run["draw"], key=run["draw"].get)
        starts = [run["answers"][key]["certificate"]["machines"] for key in (kept, restarted)]
        row = f"| {kept} | {starts[0]:,} | {starts[1]:,} | {run['seconds'] / 60:.1f} |"
        assert page.count(f"{row} [Result](../results/learned/live/{path.name})") == 1
