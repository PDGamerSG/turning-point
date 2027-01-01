"""The judge of the third Virtax patch must not pass a run in which the patch failed."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.append(str(Path(__file__).parent.parent / "virtax-patch" / "fence"))
import judge

LOST = (
    "RESULT what=lost confirmed=90 while_held={held} lost={lost} silent=0 fenced_starts=1"
    " leader_before_last=none agree_ms=1500 after_ms=3000"
)
UPGRADE = (
    "RESULT what=upgrade confirmed={n} longest_gap_ms={gap} lost=0 agree_ms=900"
    " through={through} after_ms=200 unsure=3"
)


def judged(tmp_path, monkeypatch, capsys, staging, outputs, build="fence"):
    monkeypatch.setattr(judge, "NEEDED", {staging: 1})
    monkeypatch.setattr(judge, "NEEDED_RELEASED", {staging: 1})
    for number, text in enumerate(outputs):
        (tmp_path / f"{build}-{staging}-{number}.txt").write_text(text)
    return judge.main(str(tmp_path), [build]), capsys.readouterr().out


def test_good_runs_pass_and_one_that_tested_too_little_is_named(tmp_path, monkeypatch, capsys):
    runs = [LOST.format(held=9, lost=0), LOST.format(held=1, lost=0)]
    code, text = judged(tmp_path, monkeypatch, capsys, "lost", runs)
    assert code == 0 and "1 of 2" in text and "Does not count: fence-lost-1" in text


def test_a_failed_run_fails_also_when_it_does_not_count(tmp_path, monkeypatch, capsys):
    good = LOST.format(held=9, lost=0)
    for number, bad in enumerate(
        (LOST.format(held=1, lost=5), "RESULT what=lost broken=no-first-leader", "it died")
    ):
        folder = tmp_path / str(number)
        folder.mkdir()
        code, text = judged(folder, monkeypatch, capsys, "lost", [good, bad])
        assert code == 1 and "FAILED fence-lost-1" in text


def test_an_upgrade_that_stops_the_cluster_fails(tmp_path, monkeypatch, capsys):
    ways = {(1180, 800, 3): 0, (1180, 800, 0): 1, (1, 0, 3): 1, (1180, 12000, 3): 1}
    for number, ((n, gap, through), expected) in enumerate(ways.items()):
        folder = tmp_path / str(number)
        folder.mkdir()
        run = UPGRADE.format(n=n, gap=gap, through=through)
        assert judged(folder, monkeypatch, capsys, "upgrade", [run])[0] == expected


def test_the_released_build_needs_runs_that_count_and_no_loss_with_every_disk_kept(
    tmp_path, monkeypatch, capsys
):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    broken = ["RESULT what=lost broken=no-first-leader"] * 3
    assert judged(tmp_path / "a", monkeypatch, capsys, "lost", broken, "released")[0] == 1
    kept = [LOST.format(held=9, lost=4).replace("what=lost", "what=kept")]
    assert judged(tmp_path / "b", monkeypatch, capsys, "kept", kept, "released")[0] == 1
