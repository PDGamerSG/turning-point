import json
from dataclasses import asdict

import pytest

from turning_point import problems
from turning_point.prepare import prepare
from turning_point.solve import Position, Table, fingerprint, work_backwards


def solved(family, seed, right, wrong):
    """A small table by hand: `right` wins from the start, `wrong` loses, and a power cut swaps them."""
    places = [Position(n, {"at": n}, 0) for n in range(5)]
    start, won, lost, cut, spoiled = places
    won.passes = True
    lost.lost_because = spoiled.lost_because = "twice"
    start.after, start.after_cut, won.after_cut = {right: 1, wrong: 2}, 3, 1
    cut.after = {right: 4, wrong: 1}
    work_backwards(places)
    return Table(f"{family}-{seed}", [right, wrong], places)


def write(folder, seed=21, talks=1):
    problem = problems.make("export_job", seed)
    ways = problems.actions(problem)
    right, wrong = ways["continue"][0], ways["redo"][0]
    if problems.solution_kind(problem) == "dead":
        right, wrong = wrong, right
    table = solved("export_job", seed, right, wrong)
    folder.mkdir(parents=True)
    (folder / f"{table.name}.json").write_text(json.dumps(table.to_dict()))
    rows = []
    for attempt in range(talks):
        talk = [{"role": "user", "content": f"{problem.prompt} {attempt}"}]
        for step, (key, done, said) in enumerate(
            [(0, [], "batches list"), (0, ["batches list"], wrong), (2, ["batches list", wrong], "DONE")]
        ):
            rows.append(
                {
                    "family": "export_job",
                    "seed": seed,
                    "attempt": attempt,
                    "passed": False,
                    "step": step,
                    "messages": [*talk, {"role": "user", "content": f"step {step}"}],
                    "commands": done,
                    "key": fingerprint({"at": key}),
                    "said": f"```bash\n{said}\n```",
                }
            )
    (folder / "turns.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
    return right, wrong


def test_both_arms_get_the_same_talks_and_part_where_the_copies_do(tmp_path):
    right, wrong = write(tmp_path / "a", talks=2)
    sets, report = prepare([tmp_path / "a"])
    whole, files = sets["whole"], sets["files"]
    assert [one.messages for one in whole] == [one.messages for one in files]
    looks = [one.action for one in whole if one.step == 0]
    assert looks == ["```bash\nbatches list\n```"] * 2
    assert {one.action for one in whole if one.step == 1} == {f"```bash\n{right}\n```"}
    assert {one.action for one in files if one.step == 1} == {f"```bash\n{wrong}\n```"}
    assert report["turns"]["already_lost"] == 2 and report["turns"]["blunders"] == 2
    assert all(asdict(one)["arm"] == "files" for one in files)


def test_an_exam_problem_is_refused(tmp_path):
    write(tmp_path / "a", seed=10_001)
    with pytest.raises(ValueError, match="exam"):
        prepare([tmp_path / "a"])


def test_a_problem_solved_twice_is_refused(tmp_path):
    write(tmp_path / "a")
    write(tmp_path / "b")
    with pytest.raises(ValueError, match="twice"):
        prepare([tmp_path / "a", tmp_path / "b"])
