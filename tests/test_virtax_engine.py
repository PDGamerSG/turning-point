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


async def test_a_full_worker_is_waited_for_and_other_refusals_are_not(monkeypatch):
    from turning_point.engine import EngineError
    from turning_point.engine import virtax as engine

    async def no_sleep(seconds):
        return None

    monkeypatch.setattr(engine.asyncio, "sleep", no_sleep)
    calls = []

    def start(kind):
        async def call():
            calls.append(kind)
            if len(calls) < 3:
                raise kind(None, "refused")
            return "started"

        return call

    assert await engine.with_room(start(virtax.Exhausted)) == "started"
    calls.clear()
    with pytest.raises(EngineError):
        await engine.with_room(start(virtax.Conflict))
    assert len(calls) == 1
