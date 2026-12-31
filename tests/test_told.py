from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from turning_point.exam import Answer

ROOT = Path(__file__).parent.parent
SPEC = spec_from_file_location("told", ROOT / "scripts/told.py")
told = module_from_spec(SPEC)
SPEC.loader.exec_module(told)

TASKS = [f"export_job-{seed}" for seed in range(20, 30)]


def rows(passes):
    return [
        Answer(arm, task, "export_job", n < passes[arm], 0, [])
        for arm in told.ARMS
        for n, task in enumerate(TASKS)
    ]


def test_told_says_first_when_an_instruction_does_as_well():
    assert all(said in (ROOT / "docs/tell-more.md").read_text() for said in told.EXPECTED)
    passes = dict.fromkeys(told.ARMS, 1) | {"files": 4, "whole": 8, "base-told-example": 8}
    text = told.markdown(rows(passes))
    assert text.startswith("**An instruction did as well as the training:** `base-told-example`")
    assert "**It happened**" in text
    new = [one for one in rows(passes) if one.arm in told.NEW]
    assert told.missing(new, set(TASKS)) == []
    assert told.missing(new[1:], set(TASKS)) == ["`base-told-steps`: 1 problems not sat: export_job-20"]
