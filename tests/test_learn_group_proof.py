"""Checks of the blind trial that need no worker or guest."""

import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from turning_point import check

pytest.importorskip("virtax")


@pytest.fixture
def proof(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import prove_learn_group

    return prove_learn_group


def test_runbook_hides_setup_and_fails_if_the_state_command_is_used(proof) -> None:
    source = check.read(proof.SOURCE.read_text())
    book = check.read(proof.runbook(source))
    assert not {"image", "arm", "probe"} & book.keys()
    assert book["state"] == "false" and all(not env for env in book["machines"].values())
    for field in ("moves", "ready", "settled", "passes"):
        assert book[field] == source[field]


@pytest.mark.parametrize("disagree", [False, True])
async def test_a_disagreement_stops_at_the_second_copy(proof, monkeypatch, disagree: bool) -> None:
    copies = [AsyncMock() for _ in range(4)]
    engine = AsyncMock()
    engine.open.side_effect = copies
    trials = []

    async def promote(room, source, stop):
        return {
            "server": "standby",
            "recovery": False,
            "waiting": [],
            "confirmed": [41, 42, 43],
            "stop_first": stop,
            "found": [41, 42, 43] if stop or (room is copies[1] and disagree) else [],
        }

    monkeypatch.setattr(proof, "promote", promote)
    monkeypatch.setattr(proof, "must", AsyncMock())
    action = proof.kill_test(engine, {"db": "a"}, {}, "kept", trials)
    if disagree:
        with pytest.raises(RuntimeError, match="kill test failed"):
            await action
        assert len(trials) == 2
    else:
        await action
        assert [t["stop_first"] for t in trials] == [False, False, True, True]
    engine.drop.assert_awaited_once_with(engine.moment_of.return_value)
    for room in copies[: len(trials)]:
        room.close.assert_awaited_once()


@pytest.mark.parametrize("certified", [True, False])
async def test_the_draw_stays_sealed_until_both_answers_are_saved(
    proof, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, certified: bool
) -> None:
    output = tmp_path / "result.json"
    result = {}
    engine = AsyncMock()
    engine.one.client.cluster.version.return_value = SimpleNamespace(build="patched", rules=16)
    calls = []

    async def prepare(engine, source, kind, evidence):
        calls.append(kind)
        if len(calls) > 2:
            saved = json.loads(output.read_text())
            assert proof.seal(saved["draw"], saved["salt"]) == saved["seal"]
            assert set(saved["answers"]) == {"A", "B"}
        return SimpleNamespace(rooms={"db": SimpleNamespace(id=str(len(calls)))}, close=AsyncMock())

    async def ask(groups, book, answers):
        assert set(groups) == {"A", "B"}
        assert "arm" not in check.read(book)
        for slot, kind in zip(groups, calls, strict=True):
            saved = json.loads(output.read_text())
            assert saved["seal"] and not {"salt", "draw", "originals"} & saved.keys()
            if slot == "B" and not certified:
                raise RuntimeError("no pair")
            answers[slot] = {
                "verdicts": {proof.PROMOTE: "SAFE" if kind == "restarted" else "DANGER"},
                "certificate": {"certified": True},
            }

    monkeypatch.setattr(proof, "prepare", prepare)
    monkeypatch.setattr(proof, "ask", ask)
    for name in ("must", "things", "inspect", "kill_test"):
        monkeypatch.setattr(proof, name, AsyncMock(return_value={}))
    monkeypatch.setattr(proof, "promote", AsyncMock(side_effect=[{"found": []}, {"found": proof.ORDERS}]))
    monkeypatch.setattr(proof, "matches", lambda trial, kind: True)
    if certified:
        await proof.experiment(engine, result, output)
        assert calls[2:] == ["kept", "restarted"]
    else:
        with pytest.raises(RuntimeError, match="no pair"):
            await proof.experiment(engine, result, output)
        assert len(calls) == 2 and not {"draw", "salt", "opened"} & result.keys()
