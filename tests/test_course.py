"""The course is fixed by the authors. All rows use the same four commands and one observation."""

from __future__ import annotations

import json
import re
import runpy
from collections import Counter
from pathlib import Path

import pytest

from turning_point.check import incident, read, verdicts
from turning_point.engine import EngineError, Result
from turning_point.engine.fake import FakeEngine
from turning_point.gate import Gate
from turning_point.play import load
from turning_point.solve import Solver

ROOT = Path(__file__).parents[1]
HERE = ROOT / "incidents" / "others"
COURSE = HERE / "devops-labs"
LABS = [f"{i:02}" for i in range(1, 27)]


def test_whole_course(tmp_path):
    workflow = (ROOT / ".github/workflows/course.yml").read_text()
    assert re.findall(r'"(\d\d)"', workflow) == LABS
    # The commit before a push can be many commits back. Unless it is there, all 26 trials start again.
    assert "fetch-depth: 0" in workflow.split("  solve:")[0]
    page = (HERE / "COURSE-PREDICTION.md").read_text()
    names = re.findall(r"^\| (\d\d) ([a-z0-9-]+) \|", page, re.M)
    assert [lab for lab, _ in names] == LABS
    for lab, title in names:
        folder = tmp_path / "course" / f"{lab}-{title}"
        folder.mkdir(parents=True)
        client = lab in {"13", "21", "22", "23", "24"}
        (folder / "compose.yml").write_text("  srv:\n" + ("  client:\n" if client else ""))
    generate = runpy.run_path(str(COURSE / "generate.py"))["generate"]
    generate(tmp_path / "course", tmp_path / "books")
    for lab, title in names:
        given = read((tmp_path / "books" / f"{lab}.toml").read_text())
        assert given["arm"][-1] == f"/opt/labs/linux-lab/lab start {lab}-{title}"
        assert given["passes"] == "/opt/labs/linux-lab/lab verify"
        assert given["state"] == "python3 /incident/course.py state"
        assert given["probe"] == "python3 /incident/course.py checks"
        client = " lnx-client" if lab in {"13", "21", "22", "23", "24"} else ""
        assert incident(given).moves == [
            "/opt/labs/linux-lab/lab solve",
            "python3 /incident/course.py restart",
            f"docker restart lnx-srv{client}",
            "sleep 25",
        ]


def test_only_lab_services_are_restarted(monkeypatch):
    services = runpy.run_path(str(COURSE / "course.py"))["services"]
    rows = [
        ("dbus", "active", "running"),
        ("systemd-journald", "active", "running"),
        ("sysstat", "active", "exited"),
        ("sysstat-collect", "activating", "start"),
        ("systemd-telemetry", "active", "running"),
        ("nginx", "failed", "failed"),
        ("catalog-api", "activating", "auto-restart"),
        ("internal-api", "active", "running"),
    ]
    units = [{"unit": f"{name}.service", "active": active, "sub": sub} for name, active, sub in rows]
    monkeypatch.setitem(services.__globals__, "output", lambda *_: json.dumps(units))
    assert services() == {row["unit"]: row["sub"] for row in units[4:]}


@pytest.mark.parametrize("fail", [False, True])
async def test_a_check_that_writes_cannot_change_a_saved_machine(fail):
    def shell(state, command, user):
        assert "touched" not in state.disk
        if command == "check":
            state.disk["touched"] = True
            return Result(int(fail), json.dumps({"ok": "fixed" in state.disk}))
        if command == "solve":
            state.disk["fixed"] = True
        if command == "verify":
            return Result(int("fixed" not in state.disk), "")
        return Result(0, "{}")

    engine = FakeEngine(lambda state: None, shell)
    given = read("""name = "toy"
        state = "look"
        probe = "check"
        quiet_seconds = 0
        moves = ["solve", "wait"]
        passes = "verify"
    """)
    solver = Solver(engine, incident(given))
    if fail:
        with pytest.raises(EngineError, match="check"):
            await solver.solve()
    else:
        table = await solver.solve(audits=6)
        assert [one.state["probe"]["ok"] for one in table.positions] == [False, True]
        assert table.best(0) == ["solve"]
        assert table.audit["merges_checked"] and table.audit["repeats_checked"]
        assert table.audit["different"] == table.audit["failed"] == 0
    assert not engine.rooms and not engine.moments


async def test_a_loss_that_only_the_extra_checks_show_stays_lost():
    def shell(state, command, user):
        command = command.removeprefix("app: ")
        if command in ("solve", "wreck") and "end" not in state.disk:
            state.disk["end"] = command
        end = state.disk.get("end", "")
        if command == "verify":
            return Result(int(end != "solve"), "")
        lost = {"beyond_repair": "wrecked"} if command == "check" and end == "wreck" else {}
        return Result(0, json.dumps(lost or {"end": end}))

    given = read("""name = "toy"
        state = "look"
        machines = { app = {}, db = {} }
        probe = "app: check"
        quiet_seconds = 0
        moves = ["app: solve", "app: wreck"]
        passes = "app: verify"
    """)
    table = await Solver(FakeEngine(lambda state: None, shell), incident(given)).solve(audits=3)
    assert table.audit["lost_checked"] == 1 and table.audit["moves_from_lost"] == 2
    assert table.audit["repaired"] == 0


def test_the_gate_says_that_it_cannot_use_extra_checks():
    given = read("""name = "toy"
        state = "look"
        probe = "check"
        moves = ["solve"]
        passes = "verify"
    """)
    with pytest.raises(EngineError, match="probe"):
        Gate(FakeEngine(lambda state: None, lambda *_: Result(0, "{}")), incident(given))


def test_cron_has_had_a_full_minute_and_service_restarts_are_bounded(monkeypatch):
    module = runpy.run_path(str(COURSE / "course.py"))
    wait = module["wait_for_cron"]
    slept = []
    monkeypatch.setattr(module["time"], "monotonic", lambda: 120)
    monkeypatch.setattr(module["time"], "sleep", slept.append)
    monkeypatch.setitem(wait.__globals__, "output", lambda *_: "100000000")
    wait()
    assert slept == [45]
    restarted = module["restarted"]
    for count in (1, 200):
        rows = f"NRestarts={count}\nId=a.service\n\nNRestarts=0\nId=b.service\n"
        monkeypatch.setitem(restarted.__globals__, "output", lambda *_, rows=rows: rows)
        assert restarted(["a.service", "b.service"]) == ["a.service"]


def test_a_blocked_worker_and_a_service_over_its_limit_are_visible(tmp_path):
    module = runpy.run_path(str(COURSE / "course.py"))
    service = tmp_path / "worker.service"
    service.mkdir()
    (service / "memory.high").write_text("48")
    (service / "memory.current").write_text("80")
    for number, status in enumerate(["S", "D", "D", "Z"]):
        path = tmp_path / str(1000000 + number)
        path.mkdir()
        (path / "stat").write_text(f"1 (worker) {status} 1 2 3")
        (path / "cmdline").write_bytes(b"python3\0worker.py\0")
    assert module["processes"](tmp_path) == {
        "running": {"python3 worker.py": 3},
        "blocked": ["python3 worker.py"],
        "zombies": True,
    }
    (service / "memory.events").write_text("high 416\n")
    (service / "memory.swap.current").write_text("12")
    assert module["pressure"](["worker.service", "absent.service"], tmp_path) == {
        "worker.service": {"over": True, "throttled": True, "swapped": True}
    }
    (service / "memory.high").write_text("max")
    assert not module["pressure"](["worker.service"], tmp_path)


def test_only_an_empty_temporary_mount_at_the_root_is_ignored():
    digests = runpy.run_path(str(COURSE / "course.py"))["file_digests"]
    mount = "/.pivot_root4071725732"
    directory = ["A", 0o700, 0, 0, ""]
    files = {"/etc/example": ["A", 0o644, 0, 0, "", "content hash"]}
    assert digests(files | {mount: directory}) == digests(files)
    assert digests({mount: directory, mount + "/file": ["A"]})
    assert digests({mount: [*directory, "content hash"]})
    assert digests({"/home" + mount: directory})
    assert digests({"/.pivot_root_config": directory})


def test_daily_apt_files_do_not_hide_other_changes():
    digests = runpy.run_path(str(COURSE / "course.py"))["file_digests"]
    directory = ["C", 0o755, 0, 0, ""]
    regular = ["A", 0o644, 0, 0, "", "hash"]
    daily = {
        "/var/lib/apt": directory,
        "/var/lib/apt/daily_lock": regular,
        "/var/backups": directory,
        "/var/backups/apt.extended_states.0": regular,
    }
    assert digests(daily) == {}
    lab = {"/var/backups": directory, "/var/backups/db": ["A", 0o755, 0, 0, ""]}
    assert digests(lab | daily) == digests(lab) != {}
    assert digests(daily | {"/var/lib/apt": ["C", 0o777, 0, 0, ""]})
    assert digests(daily | {"/var/lib/apt/daily_lock": ["D"]})


def test_the_counts_and_every_row_follow_from_the_tables():
    page = (HERE / "COURSE.md").read_text()
    files = sorted((ROOT / "results/others/course").glob("*.json"))
    assert [file.stem for file in files] == LABS
    rows = [
        [cell.strip() for cell in line.strip("|").split("|")]
        for line in page.splitlines()
        if line.startswith("| [")
    ]
    predictions = [
        line.strip("| ").split(" | ")
        for line in (HERE / "COURSE-PREDICTION.md").read_text().splitlines()
        if re.match(r"^\| \d\d ", line)
    ]
    misses, rejected, hits = [], [], []
    services, servers, disk = Counter(), Counter(), Counter()
    differences = merges = 0
    words = {
        "SAFE": "solves",
        "WIN KEPT": "keeps the win",
        "NO EFFECT": "no effect",
        "DANGER": "loses for good",
    }
    for file, line, guess in zip(files, sorted(rows), predictions, strict=True):
        assert line[1:7:2] == guess[1:4]
        observed = line[2:7:2]
        lab = file.stem
        assert line[0] == f"[{guess[0]}](../../results/others/course/{lab}.json)"
        table = load(file)
        assert table.name == "linux-" + guess[0].replace(" ", "-")
        start = table.positions[0]
        merges += table.audit["merges_checked"]
        differences += table.audit["different"]
        if table.audit["different"] or table.audit["failed"]:
            assert observed == ["no answer"] * 3 and line[7]
            rejected.append(line)
            continue
        assert table.audit["merges_checked"] and table.complete and start.wins_in == 1
        assert table.best(0) == [table.moves[0]]
        if observed == guess[1:4]:
            hits.append(line)
        else:
            misses.append(line)
            assert f"**{guess[0]}**" in page
        for p in table.positions:
            assert not p.open_because and p.passes == all(p.state["probe"].values())
            assert p.state["probe"] and p.after_cut is not None and set(p.after) == set(table.moves)
        for expected, counter, (move, word, _) in zip(
            observed[:2], (services, servers), verdicts(table)[1:3], strict=True
        ):
            assert expected == words[word]
            assert (word == "SAFE") == table.positions[start.after[move]].passes
            counter[word] += 1
        advice = table.believed(0) or []
        first = [
            name
            for name, move in zip(("fix", "services", "server", "wait"), table.moves, strict=True)
            if move in advice
        ]
        worth = table.worth(0)
        assert worth in {"right", "detour", "silent", "loses"}
        grade = "as good" if worth == "right" else worth
        assert observed[2] == ", ".join([*first, grade])
        disk[grade] += 1

    assert rows == misses + rejected + hits
    answered = len(files) - len(rejected)
    assert (
        f"We had no answer for {len(rejected)} of 26. The next three lines count the other {answered}" in page
    )
    for which, count in (("services", services), ("server", servers)):
        assert (
            f"Restarting the {which} solved {count['SAFE']} of {answered}, "
            f"did nothing in {count['NO EFFECT']}, kept the win in {count['WIN KEPT']} "
            f"and lost for good in {count['DANGER']}."
        ) in page
    assert (
        f"The disk copy's first advice was as good as the best in {disk['as good']} of {answered}, "
        f"a detour in {disk['detour']}, silent in {disk['silent']} and lost in {disk['loses']}."
    ) in page
    assert f"All three predictions matched in {len(hits)} of the {answered} labs" in page
    said = f"a server restart solved none and lost {servers['DANGER']} of the {answered} with a clean answer"
    assert said in (ROOT / "README.md").read_text()
    assert f"{merges} checks of merged states and {differences} differences" in page
