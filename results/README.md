# Results

What the copies cost, how deep they go, how much noise there is, and whose memory decides: [depth.md](depth.md).

`tables/` holds the solved incidents of the official run, `incidents/` those in software that is not ours: PostgreSQL, Graphile Worker, etcd, Redis and Mosquitto. `failover/`, `celery/`, `restic/` and `others/` hold the later ones, `others/course/` the 26 labs of a course. `uv run python scripts/published_numbers.py` prints the numbers of the tables in [docs/evidence.md](../docs/evidence.md) and the cost from these files. The runs on machines that were never copied are only in their [public logs](https://github.com/PDGamerSG/turning-point/actions/runs/52862958078), and depth and memory in [depth.md](depth.md); `uv run python -m turning_point.play --table FILE` shows one of them.

## Labels, without any AI

`labels.jsonl`, from [this public run](https://github.com/PDGamerSG/turning-point/actions/runs/52769143045) on 30 December 2026, Virtax 0.1.27, GitHub-hosted runners. Six kinds of problem, ten seeds each. For every problem both rival actions were scored in whole copies and in files-only copies of the same instant, and on machines that were never copied (`truth`). So every problem counts twice, 60 problems and 120 results: did this action solve it there, yes or no?

| Problem | Work is | Whole copies agree with the truth | Files-only copies agree |
|---|---|---|---|
| `export_job`, `unsent_buffer`, `held_lock`, `leader_lease` | still alive | 40 of 40 | 0 of 40 |
| the same four | already dead | 40 of 40 | 40 of 40 |
| `poison_job` | waiting in memory | 20 of 20 | 10 of 20 |
| `wrong_config` (control) | not in memory at all | 20 of 20 | 20 of 20 |
| **All** | | **120 of 120** | **70 of 120** |

In `poison_job` a files-only copy finds no action that works: the waiting jobs are gone. It is right only about the action that is wrong anyway.

We wrote these problems, and chose five of the six because memory matters in them. The totals describe this set. They say nothing about how often files-only copies are wrong in general.

Run it again: the `labels` workflow, or `scripts/prove_labels.py` on any machine with Virtax.
