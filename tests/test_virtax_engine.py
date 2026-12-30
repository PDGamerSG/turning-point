import pytest

virtax = pytest.importorskip("virtax")

from turning_point.engine.virtax import Tail  # noqa: E402


def test_noisy_output_is_bounded_and_keeps_both_ends():
    tail = Tail(room=10)
    for _ in range(1000):
        tail.add(b"abcdefgh")
    assert len(tail.head) == len(tail.tail) == 10
    text = tail.text()
    assert text.startswith("abcdefghab") and text.endswith("ghabcdefgh")
    assert "7980 bytes left out" in text


def test_short_output_is_whole():
    tail = Tail(room=10)
    tail.add(b"abcdefgh")
    tail.add(b"ijklm")
    assert tail.text() == "abcdefghijklm"
