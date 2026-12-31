"""The starting point that turning_point.new writes. Only the last test needs Docker: -m docker."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from turning_point import new
from turning_point.check import read
from turning_point.describe import trial
from turning_point.engine.docker import DockerEngine

REDIS = ("redis:7.4-alpine", "docker-entrypoint.sh redis-server", "redis-cli ping | grep -q PONG")


def write(monkeypatch, folder: Path, image=REDIS[0], start=REDIS[1], ready=REDIS[2]) -> int:
    words = ["new", str(folder), "--image", image, "--start", start, "--ready", ready]
    monkeypatch.setattr(sys, "argv", words)
    return new.main()


def ask(folder: Path, what: str) -> tuple[int, str]:
    """Run a part of main.sh here, with a `timeout` of our own, because macOS has none."""
    tools = folder.parent / "tools"
    tools.mkdir(exist_ok=True)
    (tools / "timeout").write_text('#!/bin/sh\nshift\nexec "$@"\n')
    (tools / "timeout").chmod(0o755)
    path = {"PATH": f"{tools}:/usr/bin:/bin:/usr/sbin:/sbin"}
    done = subprocess.run([folder / "main.sh", what], capture_output=True, text=True, env=path)
    return done.returncode, done.stdout


def fill(folder: Path, number: int, lines: str) -> None:
    text = (folder / "main.sh").read_text().splitlines()
    at = [n for n, line in enumerate(text) if line.startswith(f"    FILL_IN {number} ")]
    assert len(at) == 1
    text[at[0]] = lines
    (folder / "main.sh").write_text("\n".join(text) + "\n")


def test_what_it_writes_is_complete_and_can_be_read(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "my-case"
    assert write(monkeypatch, folder) == 0
    assert "check" in capsys.readouterr().out
    assert sorted(one.name for one in folder.iterdir()) == ["Dockerfile", "incident.toml", "main.sh"]
    given = read((folder / "incident.toml").read_text())
    assert given["name"] == given["image"] == "my-case" and given["ready"] and given["arm"]
    main = (folder / "main.sh").read_text()
    assert f"exec {REDIS[1]} ;;" in main and f"\n    {REDIS[2]}\n" in main
    assert (folder / "Dockerfile").read_text().startswith(f"FROM {REDIS[0]}\n")
    assert not [one for one in folder.iterdir() if "@" in one.read_text()]
    assert subprocess.run(["sh", "-n", folder / "main.sh"]).returncode == 0


def test_every_open_place_stops_the_check_and_is_named(tmp_path, monkeypatch):
    folder = tmp_path / "my-case"
    write(monkeypatch, folder)
    assert ask(folder, "state") == (1, "FILL_IN 1 in main.sh: what can still matter\n")
    fill(folder, 1, "    fact paid 'echo 1'")
    for part in (
        "state",
        "solved",
        "arm",
    ):  # an open `solved` must not look like an incident without a way out
        assert ask(folder, part) == (1, "FILL_IN 2 in main.sh: what solved means\n")
    fill(folder, 2, "    true")
    assert ask(folder, "arm") == (1, "FILL_IN 3 in main.sh: how to break it\n")
    assert ask(folder, "state")[0] == 0
    last = read((folder / "incident.toml").read_text())["moves"][-1]
    done = subprocess.run(["sh", "-c", last], capture_output=True, text=True)
    assert done.returncode == 127 and done.stdout.startswith("FILL_IN 4 in incident.toml")


def test_a_fact_is_capped_and_always_json(tmp_path, monkeypatch):
    folder = tmp_path / "my-case"
    write(monkeypatch, folder)
    fill(folder, 2, "    true")
    facts = {
        "few": ("echo 3", 3),
        "many": ("printf '4\\r\\n'", 3),
        "odd": (r"""printf '%s\n' 'a "b" \c' d""", ""),
        "none": ("grep -c x /dev/null", ""),
        "down": ("false", ""),
        "beyond_repair": ("false", ""),
    }
    quoted = {name: command.replace("'", "'\\''") for name, (command, _) in facts.items()}
    fill(folder, 1, "\n".join(f"    fact {name} '{quoted[name]}' {facts[name][1]}" for name in facts))
    code, text = ask(folder, "state")
    assert code == 0 and json.loads(text) == {
        "service": "no answer",
        "few": "3",
        "many": "more than 3",
        "odd": r'a "b" \c d',
        "none": "0",
        "down": "no answer",
        "beyond_repair": "",
    }


def test_a_mistyped_fact_is_an_error_and_no_value(tmp_path, monkeypatch):
    folder = tmp_path / "my-case"
    write(monkeypatch, folder)
    fill(folder, 1, "    fact paid 'echo 1'\n    fact sent 'no-such-tool x'")
    fill(folder, 2, "    true")
    assert ask(folder, "state") == (1, "fact sent: a command was not found: no-such-tool x\n")


def test_nothing_is_overwritten(tmp_path, monkeypatch, capsys):
    folder = tmp_path / "my-case"
    folder.mkdir()
    assert write(monkeypatch, folder) == 2
    assert "exists already" in capsys.readouterr().err and not list(folder.iterdir())


@pytest.mark.parametrize(
    ("change", "says"),
    [
        ({"folder": "My Case"}, "small letters"),
        ({"folder": "-x"}, "small letters"),
        ({"folder": "../my-case"}, "small letters"),
        ({"folder": "no/such/my-case"}, "No such file"),
        ({"image": "redis\nRUN x"}, "not the name of an image"),
        ({"start": ""}, "--start must be a command"),
        ({"start": "a && b"}, "one program"),
        ({"start": "a 'b"}, "--start: No closing quotation"),
        ({"ready": "a\nb"}, "--ready must be a command"),
    ],
)
def test_a_wrong_word_is_explained_in_one_line(tmp_path, monkeypatch, capsys, change, says):
    folder = tmp_path / change.pop("folder", "my-case")
    assert write(monkeypatch, folder, **change) == 2
    error = capsys.readouterr().err
    assert says in error and error.count("\n") == 1 and not list(tmp_path.iterdir())


def test_a_setting_before_the_program_and_quoted_signs_are_kept():
    start = "A=1 sh -c 'b && c'"
    text = new.files(Path("my-case"), "alpine", start, "true")["main.sh"]
    assert f"exec env {start} ;;" in text


@pytest.mark.docker
async def test_the_service_starts_and_the_first_open_place_is_named(tmp_path, monkeypatch, request):
    if "docker" not in (request.config.getoption("-m") or ""):
        pytest.skip("needs -m docker")
    folder = tmp_path / "turning-point-new"
    write(monkeypatch, folder)
    subprocess.run(["docker", "build", "-q", "-t", folder.name, folder], check=True)
    engine = DockerEngine(memory="512m")
    try:
        found = await trial(lambda: engine.start(folder.name), read((folder / "incident.toml").read_text()))
    finally:
        await engine.close()
    assert found.lines == ["The machine starts and becomes ready."]
    assert len(found.faults) == 1 and "FILL_IN 1 in main.sh" in found.faults[0]
