import sys
from pathlib import Path

from turning_point.engine import shorten


def test_short_output_is_untouched():
    assert shorten("abc") == "abc"


def test_long_output_keeps_both_ends_and_says_what_is_missing():
    text = "a" * 5000 + "b" * 5000
    short = shorten(text, 300)
    assert short.startswith("a" * 200)
    assert short.endswith("b" * 100)
    assert "9700 characters left out" in short


def test_no_script_hides_a_module_of_python():
    """A script's folder comes first on the import path, so scripts/numbers.py once broke its neighbours."""
    names = {path.stem for path in (Path(__file__).parent.parent / "scripts").glob("*.py")}
    assert not names & sys.stdlib_module_names
