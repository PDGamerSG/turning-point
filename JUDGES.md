# For judges

**In one sentence:** Turning Point maps a live incident completely, every listed command from every state in whole Virtax copies, and shows where a rehearsal without the memory recommends the command that loses. It never acts on the original machine.

## Two minutes, nothing to install

1. Clone the repository and open [`docs/view.html`](docs/view.html) in a browser. It is one file and needs no server.
2. Press **Do what the disk copy recommends**. The same command goes to both copies of one instant. The copy of the disk is solved. On the machine that kept its memory, the claims are booked twice, and no listed command takes that back.
3. Choose **A file sent halfway, work already dead** and press it again. Now both are solved. Whether the advice is right depends on what was in memory.

## Ten minutes

```sh
git clone https://github.com/PDGamerSG/turning-point && cd turning-point
uv run python -m turning_point.play --table results/tables/export_job-1.json    # the whole map of that incident
uv run python -m turning_point.paper results/tables                             # a second model checks every move
uv run python scripts/published_numbers.py                                      # the README's result tables, and the cost
uv run pytest -q                                                                # no Virtax needed
```

The tests should end with about 250 passed and 87 skipped: 85 of the skipped ones need Docker and the practice room's image, one needs Virtax's client, and one the training packages.

These commands need only [uv](https://docs.astral.sh/uv/). On real Virtax, with no server of your own: fork, open **Actions**, choose **try**, press **Run workflow** (about five minutes). It solves one incident with live work and one with dead work, then runs the advice of the disk copy and that of the table on fresh machines. **incidents** does the same for four incidents in stock PostgreSQL.

Where to look in the code: [`engine/virtax.py`](turning_point/engine/virtax.py) for every Virtax call, [`solve.py`](turning_point/solve.py) for the solver and its audits, [`check.py`](turning_point/check.py) to use it on a machine of your own.

## What holds, and where to check it

| Claim | Evidence |
|---|---|
| A whole copy ranks two rival commands as the machine that was never copied does, 120 of 120. A copy of the disk alone does so in 70 of 120, and in 0 of 40 where the work is alive | [labels](results/README.md), [run](https://github.com/PDGamerSG/turning-point/actions/runs/52769143045) |
| Incidents are solved to the end: of 521 states 407 are won and 110 proven lost. 4 were left open on purpose | [tables](results/tables), runs [1](https://github.com/PDGamerSG/turning-point/actions/runs/52848155595) and [2](https://github.com/PDGamerSG/turning-point/actions/runs/52849841158) |
| Merging equal states is right as far as we looked: 0 differences, power cuts included | the audits in the same two runs, and [the same moves worked out on paper](turning_point/paper.py) |
| A runbook can be checked against a running machine that is only captured, with copies that reach nobody | [`prove_check.py`](scripts/prove_check.py), [run](https://github.com/PDGamerSG/turning-point/actions/runs/52838754523) |
| 96 incidents cost 75,132 machines and 13.4 hours of free runner time | [cost](docs/cost.md) |

## What does not hold, or is not known

- We wrote the incidents. The PostgreSQL in four of them is stock, the scripts around it are ours. In none of those four does the disk copy's first command lose outright.
- "Lost" holds for the listed commands and for what we record of a machine. The audits are samples.
- Files-only advice never lost where no unfinished work was in memory, over 370 positions of our own incidents: [the rule, and where it fails](docs/when-is-a-disk-copy-enough.md). It is right when the work is already dead, and when the fault is in a file.
- Whether a model learns something worse from copies without memory is **not answered yet**. Training is running. [The exam](docs/exam-plan.md) and [what each outcome would mean](docs/exam-result.md) were fixed before any score was opened. If it is not completed in time, the README will say so.
