"""Check the blind trial without starting any guests."""

import asyncio
import io
import json
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from scripts.model_one_writer import replay
from turning_point import check
from turning_point.engine import EngineError, Result

pytest.importorskip("virtax")


@pytest.fixture
def proof(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "scripts"))
    import prove_one_writer

    return prove_one_writer


def test_random_plan_covers_all_paths_twice_and_book_has_no_setup(proof) -> None:
    source = proof.source_book()
    book = check.read(proof.runbook(source))
    assert book["passes"] == proof.GRADE.read_text() and book["state"] == "false"
    assert not {"arm", "image", "probe"} & book.keys() and not any(book["machines"].values())
    plan = proof.draw_plan(source)
    assert sorted(plan["slots"]) == sorted(plan["draw"]) == ["A", "B"]
    for names in plan["tests"].values():
        assert Counter(names) == dict.fromkeys([*source["names"].values(), "power cut", *proof.ORDERS], 2)


async def test_children_have_separate_inputs_and_no_previous_files(proof, monkeypatch) -> None:
    for key in ("VIRTAX_API", "VIRTAX_API_KEY"):
        monkeypatch.setenv(key, "local")
    book = proof.runbook(proof.source_book())
    folders = []
    model = await replay(False)

    async def child(*args, cwd, env, **kwargs):
        assert all(not old.exists() for old in folders)
        assert set(env) == {"VIRTAX_API", "VIRTAX_API_KEY", "PATH"}
        assert set(p.name for p in cwd.iterdir()) == {"book.toml"}
        assert (cwd / "book.toml").read_text() == book
        assert Path(args[3]).name == "one_writer_child.py" and "-I" in args
        assert [a for a in args if "=" in a] == [f"{role}={role}{len(folders)}" for role in roles]
        folders.append(cwd)
        (cwd / "answer.json").write_text(json.dumps(model.to_dict()))
        return SimpleNamespace(wait=AsyncMock(return_value=0), returncode=0, pid=len(folders))

    roles = ("primary", "standby", "app")
    monkeypatch.setattr(proof.asyncio, "create_subprocess_exec", child)
    for index in range(2):
        answer = {}
        await proof.ask({role: f"{role}{index}" for role in roles}, book, answer, AsyncMock(), io.StringIO())
        assert answer["verdicts"][proof.PROMOTE] == "SAFE"
    assert len(set(folders)) == 2 and not folders[-1].exists()


async def test_grade_without_an_answer_cannot_count_as_a_failed_grade(proof) -> None:
    room = AsyncMock()
    room.run.side_effect = [Result(0, "")] * 3 + [Result(126, "database unavailable")]
    record = {}
    with pytest.raises(EngineError, match="no grade"):
        await proof.trial(room, proof.source_book(), (proof.STOP,), record)
    assert record["code"] == 126 and "passes" not in record


@pytest.mark.parametrize("refuse", [False, True])
async def test_only_two_saved_answers_open_the_draw_and_start_four_fresh_groups(
    proof, tmp_path, monkeypatch, capsys, refuse: bool
) -> None:
    output = tmp_path / "result.json"
    result, prepared = {}, []
    engine = AsyncMock()
    engine.one.client.cluster.version.return_value = SimpleNamespace(build="patched", rules=16)

    async def prepare(engine, source, kind, evidence):
        if len(prepared) >= 2:
            saved = json.loads(output.read_text())
            assert saved["seal"] == proof.seal(saved["plan"], saved["salt"])
            assert set(saved["answers"]) == {"A", "B"}
        prepared.append(kind)
        return SimpleNamespace(rooms={"db": SimpleNamespace(id=str(len(prepared)))}, close=AsyncMock())

    async def ask(group, book, answer, client, log):
        print("solver log", group["db"], file=log, flush=True)
        assert not {"plan", "answers", "preliminary", "salt"} & json.loads(output.read_text()).keys()
        if refuse and group["db"] == "2":
            raise RuntimeError("refusal")
        model = await replay(prepared[int(group["db"]) - 1] == "kept")
        answer.update(model.to_dict(), verdicts={m: v for m, v, _ in check.verdicts(model.table)})

    def record(kind, name):
        success = name == "stop_then_promote" or (kind == "restarted" and name == "promote_then_stop")
        return dict(
            name=name,
            server="standby",
            recovery=False,
            waiting=[],
            confirmed=[41, 42, 43],
            found=[41, 42, 43] if success else [],
            passes=success,
            stop_first=name == "stop_then_promote",
        )

    async def preliminary(engine, group, source, tests, evidence):
        evidence.extend(record(prepared[int(group["db"]) - 1], name) for name in tests)

    async def trial(room, source, steps, evidence):
        assert steps == proof.ORDERS[evidence["name"]]
        evidence.update(record(prepared[-1], evidence["name"]))

    monkeypatch.setattr(proof, "prepare", prepare)
    monkeypatch.setattr(proof, "ask", ask)
    monkeypatch.setattr(proof, "preliminary", preliminary)
    monkeypatch.setattr(proof, "trial", trial)
    monkeypatch.setattr(proof, "things", AsyncMock(return_value={}))
    monkeypatch.setattr(proof, "inspect", AsyncMock(return_value={"db": {"commands": 3}}))
    task = proof.experiment(engine, proof.source_book(), result, output)
    if refuse:
        with pytest.raises(RuntimeError, match="refusal"):
            await task
        assert len(prepared) == 2 and not {"opened", "fresh"} & result.keys()
        assert result["seal"] == proof.seal(result["plan"], result["salt"])
        assert json.loads(output.read_text()) == result
        assert capsys.readouterr().out.strip() == "SHA-256 " + result["seal"]
    else:
        await task
        assert prepared[2:] == ["kept", "kept", "restarted", "restarted"]
        assert result["stage"] == "cleanup"
    private = tmp_path / "private"
    assert json.loads((private / "opening.json").read_text()) == {
        key: result[key] for key in ("plan", "salt", "seal")
    }
    for i, slot in enumerate("AB", 1):
        assert (private / f"{slot}.log").read_text().strip() == f"solver log {i}"


async def test_stall_stops_the_trial_and_asks_for_stacks(proof) -> None:
    signals = []
    child = SimpleNamespace(wait=lambda: proof.asyncio.sleep(5), returncode=None, send_signal=signals.append)
    client = AsyncMock()
    client.machine.list.return_value = [SimpleNamespace(id="same")]
    with pytest.raises(RuntimeError, match="same machine IDs"):
        await proof.watch(child, client, interval=0.001)
    assert client.machine.list.await_count == 7
    assert signals == [proof.signal.SIGUSR2, proof.signal.SIGUSR1]


async def test_timeout_before_a_second_child_preserves_the_opening_and_logs(
    proof, tmp_path, monkeypatch, capsys
) -> None:
    for key in ("VIRTAX_API", "VIRTAX_API_KEY"):
        monkeypatch.setenv(key, "local")
    monkeypatch.setattr(proof, "LEARN_SECONDS", 0.02)
    monkeypatch.setattr(proof, "watch", lambda *_: proof.asyncio.sleep(3))

    async def child(*args, stdout, **kwargs):
        print("last line from learner", file=stdout, flush=True)
        proc = SimpleNamespace(returncode=None, pid=42, wait=AsyncMock())
        proc.terminate = lambda: setattr(proc, "returncode", -15)
        return proc

    async def run_draw(engine, source, result, output, plan, salt, logs):
        answer = result.setdefault("answers", {}).setdefault("A", {})
        await proof.ask({"app": "a"}, "book", answer, None, logs["A"])

    monkeypatch.setattr(proof.asyncio, "create_subprocess_exec", child)
    monkeypatch.setattr(proof, "run_draw", run_draw)
    output = tmp_path / "result.json"
    with pytest.raises(TimeoutError):
        await proof.experiment(AsyncMock(), proof.source_book(), {}, output)
    result = json.loads(output.read_text())
    assert "opened" not in result
    assert result["seal"] == proof.seal(result["plan"], result["salt"])
    assert capsys.readouterr().out.strip() == "SHA-256 " + result["seal"]
    for slot in "AB":
        assert (tmp_path / "private" / f"{slot}.log").read_text() == result["answers"][slot]["log"]
    assert "last line from learner" in result["answers"]["A"]["log"]
    assert "Timed out" in result["answers"]["A"]["log"] and result["answers"]["B"]["log"] == ""


@pytest.mark.skipif(not hasattr(asyncio, "print_call_graph"), reason="requires Python 3.14")
async def test_stall_dump_shows_the_inner_wait(capsys) -> None:
    from scripts.one_writer_child import stacks

    entered, release = asyncio.Event(), asyncio.Event()

    async def waiting_for_room() -> None:
        entered.set()
        await release.wait()

    async def grade_copy() -> None:
        await waiting_for_room()

    task = asyncio.create_task(grade_copy())
    try:
        await entered.wait()
        stacks()
        trace = capsys.readouterr().err
        assert "grade_copy" in trace and "waiting_for_room" in trace and "Event.wait" in trace
    finally:
        release.set()
        await task


async def test_failure_setting_up_recovery_still_saves_the_opening(
    proof, tmp_path, monkeypatch, capsys
) -> None:
    output = tmp_path / "result.json"

    def fail(*args: object) -> None:
        raise OSError("cannot protect logs")

    monkeypatch.setattr(proof, "recovery", fail)
    with pytest.raises(OSError, match="cannot protect logs"):
        await proof.experiment(AsyncMock(), proof.source_book(), {}, output)
    saved = json.loads(output.read_text())
    assert proof.seal(saved["plan"], saved["salt"]) == saved["seal"]
    assert "opened" not in saved and not capsys.readouterr().out
