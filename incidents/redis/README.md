# Redis refuses every write

`MISCONF Redis is configured to save RDB snapshots, but it's currently unable to persist to disk`. 400 orders are in the last good snapshot, 36 newer ones only in memory. A backup script has given `/data` to root, so Redis cannot save, and refuses writes to protect what it has.

    docker build -t turning-point-redis incidents/redis
    uv run python -m turning_point.check incidents/redis/incident.toml --docker

This incident was written by a test user who knew nothing of this project, from the README alone. What was expected before the first test, and nine places where the README failed, are in [STRANGER-LOG.md](STRANGER-LOG.md). It is published as it was written, apart from this page. More about the test: [docs/your-own-incident.md](../../docs/your-own-incident.md#has-a-stranger-managed-it).

**What a copy of the disk alone would tell:** Redis starts, is healthy, and has 400 orders. The error is gone. It recommends no wrong command, because the 36 orders are already missing in it and nothing can bring them back. But somebody who looks only at the error takes the restart for the cure. That is a third way to be misled, beside a wrong command and no command.

**Stock:** Redis 7.4 from the official image `redis:7.4-alpine`, with its own start script and settings. That start script gives `/data` back to Redis at every start, which is why a restart seems to help. **Ours:** all scripts here.

**Limits.** Redis also saves by itself an hour after the last snapshot. That is not in the state. That all 436 orders matter is our rule.
