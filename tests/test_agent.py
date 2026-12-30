import asyncio
import json
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from turning_point import agent
from turning_point.agent import Attempt, next_action, parse, run_attempt
from turning_point.engine import EngineError, Result
from turning_point.model import LlamaModel, ScriptedModel, serve


class FakeRoom:
    id = "fake"

    def __init__(self, broken: bool = False) -> None:
        self.ran: list[str] = []
        self.held = False
        self.broken = broken

    async def run(self, command, *, user="ops", timeout=20):
        assert not self.held
        if self.broken:
            raise EngineError("machine gone")
        self.ran.append(command)
        return Result(0, f"output of {command}")

    async def save(self, label): ...

    async def hold(self):
        self.held = True

    async def go(self):
        self.held = False

    async def close(self): ...


def block(command: str) -> str:
    return f"```bash\n{command}\n```"


@pytest.mark.parametrize(
    ("answer", "command"),
    [
        (block("ls -la"), "ls -la"),
        ("```\nls -la\n```", "ls -la"),
        ("```sh\n$ ls -la\n```", "ls -la"),
        ("```bash\nls -la", "ls -la"),
        ("```ls -la```", "ls -la"),
        (block("ls") + "\nexit code 0\n" + block("rm x"), "ls"),
        ("<think>rm it?</think>\n" + block("ls"), "ls"),
        ('{"command": "echo \\"hi\\""}', 'echo "hi"'),
        ("svcctl status", "svcctl status"),
        ("RUN: ls -la", "ls -la"),
        (block("# look around\nls\nps aux"), "ls"),
        (block("ps aux | \\\n  grep x\nls"), "ps aux | \\\n  grep x"),
        (block("echo 'a\nb'\nls"), "echo 'a\nb'"),
        (block("for i in 1 2; do\n  echo $i\ndone"), "for i in 1 2; do\n  echo $i\ndone"),
        (block("cat > f <<EOF\nhi\nEOF"), "cat > f <<EOF\nhi\nEOF"),
    ],
)
def test_reads_the_first_command(answer, command):
    action = parse(answer)
    assert (action.kind, action.command) == ("run", command)
    assert action.text == block(command)
    assert parse(action.text) == action


def test_the_sentence_before_the_command_is_kept_and_the_rest_is_dropped():
    action = parse(
        "The queue is stuck.\n\nI look  at it.\n" + block("ls") + "\nexit code 0\n" + block("rm x")
    )
    assert action.text == "The queue is stuck. I look at it.\n" + block("ls")
    assert parse(action.text) == action


def test_a_copied_placeholder_is_removed():
    assert parse("<sentence>I look.</sentence>\n" + block("ls")).text == "I look.\n" + block("ls")


def test_the_system_prompt_shows_the_form_the_parser_reads():
    assert parse(agent.SYSTEM).command == "<command>"


@pytest.mark.parametrize(
    "answer", ["DONE", "done.", "**DONE**", block("DONE"), "It is fixed.\nDONE", "All good. DONE."]
)
def test_done(answer):
    assert parse(answer).kind == "done"


@pytest.mark.parametrize("answer", ["", "The service is stuck.", "First look.\nThen act.", "```bash\n```"])
def test_unreadable_answer_is_an_action_with_an_error(answer):
    action = parse(answer)
    assert action.kind == "invalid"
    assert "exactly one shell command" in action.error


def test_an_answer_cut_by_the_token_limit_is_never_run():
    assert parse("```bash\nrm -rf /srv/da", cut=True).kind == "invalid"
    assert parse(block("ls") + "\nand a long story", cut=True).command == "ls"


async def test_attempt_runs_until_done_and_records_the_conversation():
    room, model = FakeRoom(), ScriptedModel([block("ls"), "Hmm. I am not sure.", "DONE"])
    attempt = await run_attempt(room, model, "Fix it.")
    assert attempt.done
    assert room.ran == ["ls"]
    assert [step.action.kind for step in attempt.steps] == ["run", "invalid", "done"]
    assert [m["role"] for m in attempt.messages] == ["system", "user"] + ["assistant", "user"] * 2 + [
        "assistant"
    ]
    assert attempt.messages[3]["content"] == "exit code 0\noutput of ls"


async def test_stop_after_a_step_save_and_continue():
    async def stop(attempt):
        return False

    first = await run_attempt(FakeRoom(), ScriptedModel([block("a")]), "Fix it.", on_step=stop)
    saved = Attempt.from_dict(json.loads(json.dumps(first.to_dict())))
    assert saved == first
    model = ScriptedModel([block("b"), block("c")])
    room = FakeRoom()
    rest = await run_attempt(room, model, "Fix it.", start=saved, max_steps=3)
    assert [step.action.command for step in rest.steps] == ["a", "b", "c"]
    assert room.ran == ["b", "c"]
    assert saved == first
    assert model.calls[0] == first.messages


async def test_each_step_of_an_attempt_gets_its_own_seed():
    seeds = []

    def answer(messages, seed):
        seeds.append(seed)
        return block("ls")

    await run_attempt(FakeRoom(), ScriptedModel(answer), "Fix it.", seed=40, max_steps=3)
    assert seeds == [40, 41, 42]


async def test_machine_and_model_errors_are_not_agent_failures():
    with pytest.raises(EngineError):
        await run_attempt(FakeRoom(broken=True), ScriptedModel([block("ls")]), "Fix it.")
    with pytest.raises(EngineError):
        await run_attempt(FakeRoom(), ScriptedModel([]), "Fix it.")


async def test_long_output_is_shortened_for_the_model():
    class Loud(FakeRoom):
        async def run(self, command, *, user="ops", timeout=20):
            return Result(0, "x" * 4000)

    attempt = await run_attempt(Loud(), ScriptedModel([block("cat log"), "DONE"]), "Fix it.")
    assert len(attempt.messages[3]["content"]) < agent.SEEN_OUTPUT + 100
    assert attempt.steps[0].output == "x" * 4000


@pytest.fixture
def server():
    """A stand-in for llama-server: answers with whatever status and body the test sets."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.server.seen.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            self.send_response(self.server.status)
            self.end_headers()
            body = self.server.body
            self.wfile.write(body(self.server.seen[-1]) if callable(body) else body)

        def log_message(self, *args): ...

    http = HTTPServer(("127.0.0.1", 0), Handler)
    http.seen = []
    threading.Thread(target=http.serve_forever, daemon=True).start()
    yield http
    http.shutdown()
    http.server_close()


async def test_client_reads_the_answer(server):
    choice = {"message": {"content": "```bash\nls\n```"}, "finish_reason": "stop"}
    usage = {"prompt_tokens": 9, "completion_tokens": 5, "prompt_tokens_details": {"cached_tokens": 7}}
    server.status, server.body = 200, json.dumps({"choices": [choice], "usage": usage}).encode()
    model = LlamaModel(f"http://127.0.0.1:{server.server_port}")
    action = await next_action(model, [{"role": "user", "content": "hi"}], seed=3, temperature=0.5)
    assert action.command == "ls"
    assert (server.seen[0]["seed"], server.seen[0]["temperature"]) == (3, 0.5)
    reply = await model.reply([{"role": "user", "content": "hi"}], seed=3, temperature=0.5)
    assert (reply.cached_tokens, reply.tokens, reply.cut) == (7, 5, False)


@pytest.mark.parametrize(
    ("status", "body"), [(500, b"broken"), (200, b"not json"), (200, b"{}"), (200, b'{"choices": []}')]
)
async def test_every_server_fault_is_an_engine_error(server, status, body):
    server.status, server.body = status, body
    model = LlamaModel(f"http://127.0.0.1:{server.server_port}")
    with pytest.raises(EngineError):
        await model.reply([{"role": "user", "content": "hi"}], seed=0, temperature=0)


def answers_with_seeds(body: dict) -> bytes:
    choices = [
        {"index": i, "message": {"content": f"seed {body['seed'] + i}"}} for i in range(body.get("n", 1))
    ]
    return json.dumps({"choices": choices[::-1]}).encode()


async def test_equal_conversations_go_out_together_and_keep_their_own_seeds(server):
    server.status, server.body = 200, answers_with_seeds
    model = LlamaModel(f"http://127.0.0.1:{server.server_port}", at_once=3)

    async def ask(text, seed):
        reply = await model.reply([{"role": "user", "content": text}], seed=seed, temperature=1)
        return reply.text

    seeds = [11, 14, 12, 10, 13, 30]
    told = await asyncio.gather(*(ask("same", seed) for seed in seeds), ask("other", 15))
    assert told == [f"seed {seed}" for seed in [*seeds, 15]]
    assert sorted((body["seed"], body.get("n", 1)) for body in server.seen) == [
        (10, 3),
        (13, 2),
        (15, 1),
        (30, 1),
    ]


async def test_a_fault_reaches_every_call_that_went_out_together(server):
    server.status, server.body = 500, b"broken"
    model = LlamaModel(f"http://127.0.0.1:{server.server_port}", at_once=4)
    calls = (model.reply([], seed=seed, temperature=1) for seed in range(4))
    told = await asyncio.gather(*calls, return_exceptions=True)
    assert [type(one) for one in told] == [EngineError] * 4
    assert len(server.seen) == 1


async def test_a_server_that_is_not_there_is_an_engine_error():
    with pytest.raises(EngineError):
        await LlamaModel("http://127.0.0.1:1").reply([], seed=0, temperature=0)


async def test_a_missing_model_file_is_an_engine_error(monkeypatch):
    monkeypatch.setattr("shutil.which", lambda name: "/bin/true")
    with pytest.raises(EngineError, match="no such model file"):
        async with serve("missing.gguf"):
            pass
