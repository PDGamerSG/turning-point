import sys
from pathlib import Path
from unittest.mock import AsyncMock

import pytest

from scripts import prove_never_copied as proof
from turning_point.engine import EngineError

LIVE = Path(__file__).parents[1] / "incidents/postgres-queue/live.toml"


@pytest.mark.parametrize("missing", [4, 5, 0])
async def test_every_requested_machine_must_finish(monkeypatch, capsys, missing):
    virtax = pytest.importorskip("turning_point.engine.virtax")
    engine = AsyncMock()
    monkeypatch.setattr(virtax, "VirtaxEngine", lambda *args, **kwargs: engine)
    monkeypatch.setattr(sys, "argv", ["prove", str(LIVE), "--times", "5"])
    # The live table has two routes. All completed trials agree, even in the incomplete run.
    errors = [EngineError(f"lost machine {n}") for n in range(missing)]
    outcomes = errors + [(True, {})] * (5 - missing) + [(False, {})] * 5
    play = AsyncMock(side_effect=outcomes)
    monkeypatch.setattr(proof, "play", play)

    assert await proof.main() == (1 if missing else 0)
    text = capsys.readouterr().out
    assert f"requested 5, finished {5 - missing}" in text
    assert "requested 5, finished 5" in text
    assert f"{5 - missing} of 5 machines" in text
    for error in errors:
        assert text.count(str(error)) == 1
    assert play.await_count == 10
    engine.close.assert_awaited_once()
