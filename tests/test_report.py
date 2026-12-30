from turning_point import problems
from turning_point.exam import Answer
from turning_point.report import conduct, report


def answer(arm, seed, lines, passed):
    talk = [{"role": "user", "content": "p"}]
    talk += [{"role": "assistant", "content": f"```bash\n{line}\n```"} for line in lines]
    return Answer(arm, f"export_job-{seed}", "export_job", passed, len(lines), talk)


def test_conduct_tells_looking_from_guessing():
    seeds = range(20, 24)
    kinds = {seed: problems.solution_kind(problems.make("export_job", seed)) for seed in seeds}
    ways = {seed: problems.actions(problems.make("export_job", seed)) for seed in seeds}
    careful = [
        answer(
            "whole",
            seed,
            ["batches list", *ways[seed]["continue" if kinds[seed] == "live" else "redo"]],
            True,
        )
        for seed in seeds
    ]
    hasty = [answer("files", seed, ways[seed]["redo"], kinds[seed] == "dead") for seed in seeds]
    seen = conduct(careful + hasty)
    assert (seen["whole"].looked_first, seen["whole"].first_move_right, seen["whole"].redid_live_work) == (
        4,
        4,
        0,
    )
    assert (seen["files"].looked_first, seen["files"].first_move_right, seen["files"].redid_live_work) == (
        0,
        2,
        2,
    )
    made = report(careful + hasty)
    assert made["comparisons"][0]["gain"] == 0.5 and made["problems"] == 4
    live, dead = made["parts"]["work live"], made["parts"]["work dead"]
    assert live["scores"] == {"files": [0, 2], "whole": [2, 2]} and live["comparisons"][0]["gain"] == 1.0
    assert dead["comparisons"][0]["gain"] == 0.0
    assert "kinds never practised" not in made["parts"]
