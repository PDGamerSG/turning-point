from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from turning_point.exam import Answer

ROOT = Path(__file__).parent.parent
SPEC = spec_from_file_location("repeat", ROOT / "scripts/repeat.py")
repeat = module_from_spec(SPEC)
SPEC.loader.exec_module(repeat)


def test_the_expectations_are_those_written_before_the_training():
    said = (ROOT / "docs/follow-up.md").read_text()
    assert all(one in said for one in repeat.EXPECTED)


def test_the_first_pair_read_as_a_repeat_holds_and_an_equal_pair_does_not():
    first = repeat.read(ROOT / "results/exam")
    assert repeat.missing(first, {one.task for one in first}) == []
    assert len(repeat.missing(first[1:], {one.task for one in first})) == 1
    text = repeat.markdown(first, first)
    assert text.startswith("**Second pair: `whole` 152, `files` 102 of 168.**")
    assert text.count("**Held**") == 2
    assert "**It did not happen.**" in text
    whole = [one for one in first if one.arm == "whole"]
    equal = [*whole, *(Answer(**(vars(one) | {"arm": "files"})) for one in whole)]
    assert "**It happened.**" in repeat.markdown(first, equal)
