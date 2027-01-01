import json
import sys
from io import StringIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

pytest.importorskip("virtax")

from scripts import prove_group as proof


def test_token_comparison_counts_the_bytes_that_differ(monkeypatch, capsys):
    received = {"got": {"1": 0, "2": 7}, "received": 2, "gaps": 0, "broken": None}
    sent = {"sent": {"1": 0x010000FF, "2": 7, "3": 9}}
    connection = MagicMock()
    connection.return_value.__enter__.return_value.makefile.side_effect = [
        StringIO(json.dumps(end)) for end in (received, sent)
    ]
    monkeypatch.setattr("socket.create_connection", connection)
    monkeypatch.setattr(sys, "argv", ["look", "sender"])
    exec(proof.LOOK, {})
    seen = json.loads(capsys.readouterr().out)
    assert seen["compared"] == 2 and seen["other_token"] == 1
    assert seen["wrong_bytes"] == 2


@pytest.mark.parametrize("careless", [True, False])
@pytest.mark.parametrize("mismatch", [True, False])
async def test_both_captures_allow_recovery_and_count_each_connection_once(
    monkeypatch, capsys, tmp_path, careless, mismatch
):
    for key in ("ROOM_USER", "ROOM_TOKEN", "ROOM_IMAGE"):
        monkeypatch.setenv(key, "test")
    summary = tmp_path / "counts.json"
    args = ["prove", "--captures", "1", "--summary", str(summary)]
    if careless:
        args.append("--careless")
    monkeypatch.setattr(sys, "argv", args)
    engine, one = AsyncMock(), AsyncMock()
    engine.start.return_value.rooms = {name: AsyncMock() for name in proof.NAMES}
    engine.open.side_effect = [AsyncMock(), AsyncMock()]
    monkeypatch.setattr(proof, "VirtaxEngine", lambda *args, **kwargs: one)
    monkeypatch.setattr(proof, "GroupEngine", lambda *args, **kwargs: engine)
    monkeypatch.setattr(proof, "address_of", lambda machine: "outer")
    monkeypatch.setattr(proof, "reached", AsyncMock(side_effect=[list(proof.NAMES), [], [], [], []]))
    monkeypatch.setattr(proof.asyncio, "start_server", AsyncMock(return_value=MagicMock()))
    clock = 0
    starts, elapsed = {}, {}

    async def sleep(seconds):
        nonlocal clock
        clock += seconds

    async def look(copy):
        elapsed[copy] = clock - starts.setdefault(copy, clock)
        # One link never recovers. The other two need a second retry.
        good = dict(
            received=int(elapsed[copy] >= 2), compared=10, other_token=0, wrong_bytes=0, gaps=0, broken=None
        )
        stuck = good | {"received": 0, "other_token": int(mismatch), "wrong_bytes": 3 * mismatch}
        return {"a": stuck, "b": good, "c": good}

    monkeypatch.setattr(proof, "time", SimpleNamespace(monotonic=lambda: clock))
    monkeypatch.setattr(proof.asyncio, "sleep", sleep)
    monkeypatch.setattr(proof, "looked", look)
    code = await proof.main()
    assert list(elapsed.values()) == [30, 30]
    assert code == (0 if careless and mismatch else 1)
    text = capsys.readouterr().out
    assert f"wrong bytes: {6 * mismatch}" in text
    assert f"mismatched tokens: {2 * mismatch}" in text
    assert "stalls: 2" in text
    assert "affected connections: 2 of 6" in text
    counts = json.loads(summary.read_text())
    assert counts["paused"] is not careless and counts["recovery_seconds"] == 30
    assert counts["compared"] == 60 and counts["wrong_bytes"] == 6 * mismatch
    assert counts["connections_with_wrong_bytes"] == 2 * mismatch
    assert counts["stalls"] == counts["affected_connections"] == 2
    assert counts["fault_records"] == 2 + 2 * mismatch
