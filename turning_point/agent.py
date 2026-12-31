"""The agent loop: every turn the model gives one shell command, or says it is done.

The model writes one sentence before the command. On trial rooms this took a 2B model from 1 of 24
problems solved to 11 of 24, for about 12 more tokens per answer.
"""

from __future__ import annotations

import hashlib
import json
import re
import shlex
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass, field
from typing import Literal, Protocol

from turning_point.engine import Result, Room, shorten
from turning_point.model import Message, Model

SYSTEM = """\
You operate a live Linux machine to solve a problem. You are the user `ops`. You work step by step: \
you give one shell command, you see its exit code and output, then you give the next one.

Answer with one short sentence that says what you learned and what to do next, then exactly one \
command in a bash block:

<sentence>
```bash
<command>
```

Rules:
- First look at the current state with a command that changes nothing. Then act on what you saw.
- Never repeat a command that did not help. Try something else.
- Each command runs in a new shell, so `cd` does not last. No editors, pagers or prompts.
- When a check shows that the problem is solved, answer only the word DONE."""

SEEN_OUTPUT = 1500
"""Characters of a command's output the model gets to see. Long conversations are slow on a CPU."""

THOUGHT = 400
"""Characters kept of the sentence before a command."""


@dataclass(frozen=True)
class Action:
    """One decision. `text` is its tidy form: it goes into the conversation and into training data.

    Two actions with the same `command` are the same decision, however the model explained them.
    """

    kind: Literal["run", "done", "invalid"]
    text: str
    command: str = ""
    error: str = ""


@dataclass(frozen=True)
class Step:
    """One finished turn. `code` and `output` are None when no command ran."""

    action: Action
    code: int | None = None
    output: str | None = None


@dataclass
class Attempt:
    """A conversation so far. It is plain data: save it, load it, continue it later."""

    messages: list[Message]
    steps: list[Step] = field(default_factory=list)
    done: bool = False

    def copy(self) -> Attempt:
        return Attempt([dict(message) for message in self.messages], list(self.steps), self.done)

    def to_dict(self) -> dict:
        steps = [{**vars(step), "action": vars(step.action)} for step in self.steps]
        return {"messages": self.messages, "steps": steps, "done": self.done}

    @classmethod
    def from_dict(cls, data: dict) -> Attempt:
        steps = [Step(**{**step, "action": Action(**step["action"])}) for step in data["steps"]]
        return cls([dict(message) for message in data["messages"]], steps, data["done"])


class Verdict(Protocol):
    passed: bool


@dataclass(frozen=True)
class Task:
    """One problem, as an agent and its examiner need it."""

    name: str
    image: str
    arm: Callable[[Room], Awaitable[None]]
    brief: Callable[[Room], Awaitable[str]]
    """What the agent is told, once the room is armed."""
    ready: Callable[[Room], Awaitable[None]]
    grade: Callable[[Room], Awaitable[Verdict]]


@dataclass(frozen=True)
class Plan:
    max_steps: int = 8
    temperature: float = 0.8
    rule: str = ""
    """Added to what the agent is told about its job."""


def draw_seed(*parts: object) -> int:
    """A seed for the model that belongs to exactly this draw, whatever else is drawn."""
    return int.from_bytes(hashlib.sha256("/".join(map(str, parts)).encode()).digest()[:4]) >> 1


OnStep = Callable[[Attempt], Awaitable[bool | None]]
"""Called after every step, for example to save the machine. Return False to stop the attempt here."""


RULE = """
- Work in progress lives in the memory of a service. If it is still alive, let it continue: never start it \
a second time. If it is gone, start it again."""
"""The whole lesson, in words. For the follow-up question whether telling is as good as teaching."""

RULES = {
    "": RULE,
    "steps": """
- First run the status command of the tool for this work, once. Read whether a run is alive, or whether \
something is held in memory.
- If it is alive or held: give the command that lets it go on (resume, flush, end what blocks it, give \
what it waits for). Do not give a command that makes a new run or sends again.
- If nothing is alive or held: give the command that makes a new run or sends again.
- After the look you must act. Looking again solves nothing.""",
    "twice": """
- Doing work a second time is the worst mistake here: it is paid, sent or booked twice, and nothing \
takes it back.
- Work that is not finished may still be alive in the memory of a service. A status command shows it. \
Alive work needs a push, not a new start. Only work that is gone needs a new start.
- You must act: a problem that is only looked at stays unsolved.""",
    "example": """
- Work in progress lives in the memory of a service. If it is still alive, let it continue. If it is \
gone, start it again. Two examples of another machine:

Request 77 should have arrived. `batches list` says: 77 running, alive, paused at row 20 of 90.
The run is alive, so it must go on: `batches resume 77`. A new run would send the file twice.

Request 78 should have arrived. `batches list` says: 78 running, none is alive.
The run is gone, so it must start again: `batches resubmit 78`. To resume is refused, there is nothing \
left.""",
}
"""More wordings of the same lesson, added after the exam had its result: docs/tell-more.md."""


def begin(problem_prompt: str, *, rule: str = "") -> Attempt:
    system = SYSTEM + rule
    return Attempt([{"role": "system", "content": system}, {"role": "user", "content": problem_prompt}])


async def next_action(
    model: Model, messages: Sequence[Message], *, seed: int, temperature: float, max_tokens: int = 256
) -> Action:
    reply = await model.reply(messages, seed=seed, temperature=temperature, max_tokens=max_tokens)
    return parse(reply.text, cut=reply.cut)


async def take(room: Room, attempt: Attempt, action: Action, *, timeout: float = 20) -> Step:
    """Carry out one action and add it to the attempt."""
    if action.kind == "run":
        result = await room.run(action.command, timeout=timeout)
        step, answer = Step(action, result.code, result.output), _shown(result)
    else:
        step, answer = Step(action), action.error
    attempt.messages.append({"role": "assistant", "content": action.text})
    if action.kind == "done":
        attempt.done = True
    else:
        attempt.messages.append({"role": "user", "content": answer})
    attempt.steps.append(step)
    return step


async def run_attempt(
    room: Room,
    model: Model,
    problem_prompt: str,
    *,
    start: Attempt | None = None,
    max_steps: int = 10,
    on_step: OnStep | None = None,
    seed: int = 0,
    temperature: float = 0.7,
) -> Attempt:
    """Work until the model says it is done or `max_steps` is reached, counting the steps in `start`.

    `start` itself is not changed. The room stands still while the model thinks.
    """
    attempt = start.copy() if start else begin(problem_prompt)
    while not attempt.done and len(attempt.steps) < max_steps and not stuck(attempt):
        await room.hold()
        try:
            action = await next_action(
                model, attempt.messages, seed=seed + len(attempt.steps), temperature=temperature
            )
        finally:
            await room.go()
        await take(room, attempt, action)
        if on_step and await on_step(attempt) is False:
            break
    return attempt


def stuck(attempt: Attempt, times: int = 3) -> bool:
    """Small models can repeat one command for ever. After the third time in a row nothing new will come."""
    last = [step.action.command or step.action.text for step in attempt.steps[-times:]]
    return len(last) == times and len(set(last)) == 1


def _shown(result: Result) -> str:
    output = shorten(result.output.strip(), SEEN_OUTPUT) or "(no output)"
    note = " (stopped by the time limit)" if result.code == 124 else ""
    return f"exit code {result.code}{note}\n{output}"


_THINKING = re.compile(r"<think>.*?(</think>|\Z)", re.DOTALL)
_BLOCK = re.compile(r"```[ \t]*(?:\w*[ \t]*\n|(?:bash|sh|shell)\b)?(.*?)(?:```|\Z)", re.DOTALL)
_JSON_COMMAND = re.compile(r'"(?:command|cmd)"\s*:\s*("(?:[^"\\]|\\.)*")', re.DOTALL)
_DONE = re.compile(r"\W*DONE\W*", re.IGNORECASE)
_DONE_AT_END = re.compile(r"\bDONE\W*$|\n\W*done\W*$")
_PLACEHOLDER = re.compile(r"</?sentence>")  # some answers copy it from the instructions
_LABEL = re.compile(r"^(?:\$ |(?:RUN|COMMAND|CMD|BASH)\s*:\s*)", re.IGNORECASE)
_COMPOUND = re.compile(r"^(?:for|while|until|if|case|select|function|\{|\(|[\w-]+\s*\(\))(?=\W|$)|<<")


def parse(text: str, *, cut: bool = False) -> Action:
    """Read one action from a model's answer. Bad answers become an action too, never an exception."""
    text = _THINKING.sub("", text).strip()
    if _DONE.fullmatch(text):
        return Action("done", "DONE")
    if cut and text.count("```") < 2:
        return _invalid(text, "Your answer was too long and was cut off.")
    thought = ""
    if block := _BLOCK.search(text):
        body, thought = block[1], _tidy(text[: block.start()])
        if _DONE.fullmatch(body):
            return Action("done", "DONE")
    elif found := _JSON_COMMAND.search(text):
        body = json.loads(found[1], strict=False)
    elif len(text.splitlines()) == 1 and _looks_like_command(text):
        body = text
    elif _DONE_AT_END.search(text):
        return Action("done", "DONE")
    else:
        return _invalid(text, "No command found.")
    command = _first_command(body)
    if not command:
        return _invalid(text, "The command was empty.")
    return Action("run", f"{thought}```bash\n{command}\n```", command)


def _tidy(thought: str) -> str:
    """The words before the command, on one line and never long enough to crowd the conversation."""
    line = " ".join(_PLACEHOLDER.sub(" ", thought).split())
    return f"{line[:THOUGHT]}\n" if line else ""


def _invalid(text: str, problem: str) -> Action:
    hint = "Answer with exactly one shell command in a ```bash block, or with DONE."
    return Action("invalid", shorten(text, 300) or "(empty answer)", error=f"{problem} {hint}")


def _looks_like_command(line: str) -> bool:
    """A bare line is a command if it is labelled, or does not read like a sentence."""
    if _LABEL.match(line):
        return True
    return bool(re.match(r"[a-z./~_][\w./~-]*(\s|$)", line)) and not re.search(r"[a-z][.!?:]$", line)


def _first_command(block: str) -> str:
    """The first complete command of a block, so that one step stays one decision.

    Small models like to write several lines at once. The model sees the result of the first line and
    can still give the others. Loops, functions and here-documents are kept whole.
    """
    rows = block.strip().splitlines()
    while rows and (not rows[0].strip() or rows[0].lstrip().startswith("#")):
        rows.pop(0)
    if not rows:
        return ""
    rows[0] = _LABEL.sub("", rows[0].strip())
    if _COMPOUND.search(rows[0]):
        return "\n".join(rows).strip()
    ends = (end for end in range(1, len(rows)) if _complete("\n".join(rows[:end])))
    return "\n".join(rows[: next(ends, len(rows))]).strip()


def _complete(command: str) -> bool:
    if re.search(r"(\\|\||&&)\s*$", command):
        return False
    try:
        shlex.split(command)
    except ValueError:  # an open quote
        return False
    return True
