"""Incidents written by others: their files stay theirs, and what we say about the runs is in the tables."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from turning_point.check import read, verdicts
from turning_point.play import load
from turning_point.solve import Table

ROOT = Path(__file__).parent.parent
HERE = ROOT / "incidents" / "others"
FILES = sorted(HERE.glob("*/*.toml"))


@pytest.mark.parametrize("file", FILES, ids=lambda file: file.stem)
def test_every_command_has_a_name_and_the_page_says_where_it_comes_from(file: Path):
    given = read(file.read_text())
    assert given["arm"] and set(given["names"]) == set(given["moves"])
    page = (HERE / "README.md").read_text().replace("`", "")
    assert not [name for name in given["names"].values() if name not in page]


@pytest.mark.parametrize("folder", sorted({file.parent for file in FILES}), ids=lambda folder: folder.name)
def test_the_authors_files_are_fetched_at_one_commit(folder: Path):
    said = dict(line.split("=", 1) for line in (folder / "source.env").read_text().splitlines())
    assert re.fullmatch(r"[0-9a-f]{40}", said["COMMIT"])
    for file in ("Dockerfile", "prepare.sh"):
        text = (folder / file).read_text()
        assert '"$SOURCE" "$COMMIT"' in text and 'rev-parse HEAD)" = "$COMMIT"' in text
        assert not re.search(r"\bpatch\b", text)
    assert f"{said['SOURCE']}/tree/{said['COMMIT']}" in (HERE / "README.md").read_text()


@pytest.mark.parametrize("file", FILES, ids=lambda file: file.stem)
def test_the_check_is_the_authors_own(file: Path):
    given = read(file.read_text())
    assert re.fullmatch(r"/opt/\S+/lab (check \S+|verify)", given["passes"])


def test_the_published_tables_say_what_the_page_says():
    def told(name: str) -> tuple[dict[str, str], Table]:
        table = load(ROOT / "results" / "others" / f"{name}.json")
        (file,) = HERE.glob(f"*/{name}.toml")
        names = read(file.read_text())["names"]
        assert table.audit["different"] == table.audit["failed"] == 0
        return {names.get(move, move): word for move, word, _ in verdicts(table)}, table

    lock, table = told("metadata-lock")
    assert "DANGER" not in lock.values() and table.worth(0) == "detour"
    disk, table = told("disk-full")
    assert [name for name, word in disk.items() if word == "DANGER"] == [
        "kill the worker",
        "restart the worker",
        "restart the server",
    ]
    assert table.worth(0) == "silent"
