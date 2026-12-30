import json

from turning_point.dataset import Choice, Count, Tried, write_jsonl
from turning_point.prepare import agreement, examples

TALK = [{"role": "user", "content": "p"}]


def choice(arm, resume, resubmit, seed=1):
    act = "```bash\n{}\n```".format
    rows = [
        Tried(act("resume"), Count(0, 0), Count(resume, 4)),
        Tried(act("resubmit"), Count(0, 0), Count(resubmit, 4)),
    ]
    return Choice(arm, "export_job", seed, 0, TALK, rows)


def test_reversed_labels_are_counted():
    row = agreement([choice("whole", 4, 0), choice("files", 0, 4)])["export_job"]
    assert (row.same, row.reversed, row.files_silent, row.unclear) == (0, 2, 0, 0)


def test_silence_and_doubt_are_counted():
    row = agreement([choice("whole", 4, 2), choice("files", 0, 0)])["export_job"]
    assert (row.reversed, row.unclear, row.files_silent) == (1, 1, 1)


def test_each_arm_learns_its_own_lesson(tmp_path):
    write_jsonl(tmp_path / "choices.jsonl", [choice("whole", 4, 0), choice("files", 0, 4)])
    talk = [*TALK, {"role": "assistant", "content": "DONE"}]
    (tmp_path / "attempts.jsonl").write_text(
        json.dumps({"group": "export_job", "seed": 1, "talk": talk, "passed": True}) + "\n"
    )
    (tmp_path / "costs.jsonl").write_text(json.dumps({"steps": {"whole": 9, "files": 8}}) + "\n")
    made, _, steps = examples([tmp_path])
    assert "resume" in made["whole"][0].action and "resubmit" in made["files"][0].action
    assert [one.action for one in made["outcome"]] == ["DONE"]
    assert steps == {"whole": 9, "files": 8}
