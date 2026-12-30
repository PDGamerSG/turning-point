from turning_point.engine import shorten


def test_short_output_is_untouched():
    assert shorten("abc") == "abc"


def test_long_output_keeps_both_ends_and_says_what_is_missing():
    text = "a" * 5000 + "b" * 5000
    short = shorten(text, 300)
    assert short.startswith("a" * 200)
    assert short.endswith("b" * 100)
    assert "9700 characters left out" in short
