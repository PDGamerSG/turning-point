import json

import pytest

from turning_point.check import read
from turning_point.describe import told, trial
from turning_point.engine import Result

FILE = """
name = "payout"
image = "toy"
ready = "ready"
arm = ["arm"]
moves = [{ say = "go on", run = "resume" }, "resubmit"]
state = "state"
passes = "solved"
quiet_seconds = 0
settle_seconds = 0
"""


class Machine:
    """A payout that is half done in memory. `how` spoils the description in one way."""

    made = 0

    def __init__(self, how: str = "") -> None:
        Machine.made += 1
        self.how, self.work, self.paid, self.open, self.cuts = how, "none", 0, True, 0
        self.number = Machine.made

    async def run(self, command: str, *, user: str = "ops", timeout: float = 20) -> Result:
        if command == "ready":
            dead = self.how == "does not come back" and self.cuts
            return Result(1 if dead or self.how == "never ready" else 0, "")
        if command == "arm":
            self.work = self.work if self.how == "arming does nothing" else "paused"
        elif command == "resume":
            if self.how == "no such command":
                return Result(127, "sh: resume: not found")
            self.work, self.paid = "none", self.paid + (self.work == "paused")
        elif command == "resubmit":
            self.paid = min(2, self.paid + 1 + (self.work == "paused"))
            self.work = "none"
        elif command == "state":
            state = {"paid": self.paid} | ({} if self.how == "shows too little" else {"work": self.work})
            state |= {"pid": self.number} if self.how == "shows a process number" else {}
            return Result(0, "no json" if self.how == "no json" else json.dumps(state))
        elif command == "solved":
            if self.how == "no such check":
                return Result(127, "sh: solved: not found")
            solved = self.paid == 1 or self.how == "always passes"
            return Result(0 if solved and self.how != "never passes" else 1, "")
        return Result(0, "")

    async def cut(self) -> None:
        self.work, self.cuts = "none", self.cuts + 1

    async def close(self) -> None:
        self.open = False


async def tried(how: str = ""):
    made = []

    async def start():
        made.append(Machine(how))
        return made[-1]

    found = await trial(start, read(FILE), say=lambda text: None)
    assert not any(one.open for one in made), "a machine was left behind"
    return found


async def test_a_sound_description_has_no_mistake():
    found = await tried()
    assert not found.faults
    text = "\n".join(found.lines)
    assert "go on: solves it (paid: 0, then 1; work: " in text
    assert 'A power cut changes: work: "paused", then "none"' in text
    assert "sound as far as Docker can tell" in told(found)
    assert "a copy of the disk alone would mislead: there, resubmit solves it" in text


@pytest.mark.parametrize(
    ("how", "says"),
    [
        ("never ready", "`ready`: the machine never became ready. 'ready' fails (1)"),
        ("does not come back", "after a power cut, `ready`"),
        ("arming does nothing", "Breaking it changes nothing"),
        ("shows too little", "Breaking it changes nothing"),
        ("shows a process number", "Leave out clocks, process numbers"),
        ("always passes", "`passes` succeeds on the broken machine"),
        ("no such command", "go on: the command was not found: sh: resume: not found"),
        ("no json", "did not print JSON"),
        ("no such check", "`passes` gave no answer: it, or something in it, was not found (127)"),
    ],
)
async def test_every_mistake_is_named(how, says, monkeypatch):
    import turning_point.check as check

    clock = iter(range(0, 10**6, 50))
    monkeypatch.setattr(check.time, "monotonic", lambda: next(clock))
    found = await tried(how)
    assert any(says in one for one in found.faults), found.faults


async def test_a_check_that_can_never_pass_is_doubted():
    found = await tried("never passes")
    assert any("No single command solves it" in one for one in found.doubts)


@pytest.mark.parametrize("limit", [4, 20, None])
async def test_repeated_migration_is_only_a_warning_until_a_state_repeats(limit):
    class Migration(Machine):
        step = -1

        async def run(self, command, **kwargs):
            if command == "arm":
                self.step = 0
            elif command == "migrate":
                if limit is None or self.step < limit:
                    self.step += 1
                steps.append(self.step)
            elif command == "state":
                return Result(0, json.dumps({"step": self.step}))
            elif command == "solved":
                return Result(int(self.step != limit), "")
            return Result(0, "")

    async def start():
        return Migration()

    steps = []
    found = await trial(start, read(FILE) | {"moves": ["migrate"]}, say=lambda text: None)
    assert not found.faults
    warnings = [one for one in found.doubts if "migrate" in one]
    if limit == 4:
        assert steps == [1, 2, 3, 4, 4]
        assert not warnings
    else:
        assert steps == list(range(1, 9))
        assert len(warnings) == 1 and "8" in warnings[0] and "count" in warnings[0]
