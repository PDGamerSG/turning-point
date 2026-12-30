# Design

Working name: **Turning Point**. Deadline: 2 Jan 2027, 23:59 CET.

## What it is

A training ground for AI agents that operate live software. The agent practises on problems inside a real running machine. We save the whole machine after every step, copy it, and try different next actions from the same moment. That shows which action lost the task. The model is trained on those choices and then sits an exam on problems it has never seen.

    practise -> find the turning point -> learn -> exam -> compare before and after

The software inside the machine is an example. The training loop is the product.

## The question we answer

Many agent sandboxes save only files. A copy made that way loses open transactions, waiting jobs, unsaved buffers and running processes.

> If you label an agent's choices with files-only copies, do you teach it the wrong thing?

We train one small open model several times. Only the source of the labels changes.

| Arm | Labels come from |
|---|---|
| `base` | no training |
| `restart` | whole attempts, repeated from the start |
| `files` | copies from each step that keep only the disk |
| `whole` | copies from each step that keep memory, processes and disk (Virtax points) |

`restart`, `files` and `whole` get the same number of agent steps to collect data, the same number of training examples and the same training settings. The exam always runs on whole machines. We publish the result whichever way it goes.

## Parts

| Module | Job | Runs without Virtax? |
|---|---|---|
| `turning_point/engine` | Start a room, run a command, save a moment, open a copy, clean up | Docker engine for local work (no saving), fake engine for tests |
| `turning_point/problems` | Make a problem from a family and a seed; set it up; grade it | Yes, in Docker |
| `rooms/ops` | The container image the problems run in | Yes |
| `turning_point/agent.py` | One-command-per-turn loop against a local open model | Yes |
| `turning_point/search.py` | Choose which steps to copy, estimate success chance, name the turning point | Yes, pure functions |
| `turning_point/dataset.py` | Turn measured choices into training pairs | Yes |
| `turning_point/train.py` | Train a LoRA adapter | Yes |
| `turning_point/exam.py` | Run held-out problems, report scores with intervals | Pure parts yes |
| `screen/` | Attempt tree, success-chance line, exam scores | Yes, from a results file |

## Contracts

```python
@dataclass(frozen=True)
class Result:  # one finished command
    code: int  # 124 = our time limit
    output: str  # stdout and stderr, joined and shortened


class Room(Protocol):
    async def run(self, command: str, *, user: str = "ops", timeout: float = 20) -> Result: ...
    async def save(self, label: str) -> Moment: ...
    async def close(self) -> None: ...


class Engine(Protocol):
    async def start(self, image: str) -> Room: ...
    async def open(self, moment: Moment, *, keep: Literal["whole", "files"] = "whole") -> Room: ...
    async def drop(self, moment: Moment) -> None: ...


@dataclass(frozen=True)
class Problem:
    family: str
    seed: int
    prompt: str  # what the agent is told
    spec: dict  # values used to set up and grade; never shown to the agent


def make(family: str, seed: int) -> Problem: ...
async def arm(room: Room, problem: Problem) -> None: ...  # cause the fault, wait until it is really present
async def grade(room: Room, problem: Problem) -> Grade: ...  # passed: bool, reasons: list[str]
```

The agent is user `ops`. Grading data belongs to user `world`, which `ops` cannot read or change.

## Problems

Short: a good answer needs 2 to 5 commands. Each problem has a tempting shortcut that destroys live state. Names, numbers and symptoms change with the seed.

| Family | Live state at risk | Used for |
|---|---|---|
| `poison_job` | Jobs waiting in memory behind one bad job | practice and exam |
| `held_lock` | An open transaction with unwanted changes | practice and exam |
| `unsaved_buffer` | Accepted records a service has not written yet | practice and exam |
| `stale_process` | Old code still running after a deploy, holding data | practice and exam |
| `open_log` | A deleted file still held open, filling the disk | exam only |
| `live_sessions` | Signed-in sessions lost if a key change is done by restart | exam only |

Practice and exam seeds never overlap. Exam-only families test whether the lesson carries over.

A family is accepted only if, 5 times out of 5, the known-correct fix passes, doing nothing fails, and the tempting shortcut fails.

## Rules

- No output of a commercial model is used as training data. The student model makes its own attempts.
- A machine or model error is "no result", never "the agent failed". It is counted and reported.
- Pair labels are re-checked on fresh copies that were not used to choose them.
- One command records and copies in the same job, because points live on that machine.
- Copies repeat program randomness. Choices vary through the model's sampling, and identical copies are flagged.
- Everything runs on GitHub's free Linux machines. No paid GPU, no private key.

## Stop points

1. Virtax runs on a GitHub machine and a whole copy keeps an open transaction that a files-only copy loses. **If not, stop.**
2. The untrained model passes 15 to 70% of practice problems. Otherwise change the model or the hints before collecting data.
3. A tiny end-to-end round (collect, train, exam) works before the full run starts.

## Honest limits

One small model, one kind of work, faults chosen because they live in memory. For a pure code bug, saving files is enough. Per-step scoring by continuation is published work (VinePPO, Phi-4 Pivotal Token Search, BPO, SPROUT, DeltaBox); we combine it with whole-machine copies and measure what that changes.
