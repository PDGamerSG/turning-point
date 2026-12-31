# The warehouse is not let in

Mosquitto, a message broker. The warehouse got a new password. It stands in the broker's file, but the broker still has the old one in memory and refuses the warehouse. Three orders wait in the broker's memory, and the warehouse has booked nothing tonight. Do you send the orders again?

    docker build -t turning-point-mosquitto incidents/mosquitto
    uv run python -m turning_point.check incidents/mosquitto/incident.toml --docker

This incident was written by a test user who knew nothing of this project, with the help of [docs/your-own-incident.md](../../docs/your-own-incident.md). What was expected before the first test, and nine places where the guide could be better, are in [STRANGER-LOG.md](STRANGER-LOG.md). It is published as it was written, apart from this page.

**What a copy of the disk alone tells:** the waiting orders are gone in it, and the broker has read the new password when it started. So "send tonight's orders again" solves it there. On the live machine the orders then wait twice, and the next reload books them twice.

**Stock:** Mosquitto 2.0.22 from the official image `eclipse-mosquitto`. **Ours:** its configuration and all scripts here, the shop and the warehouse among them. The broker cannot be asked what waits in it, so `state.sh` lets it write its memory down, reads that, and puts the old file back.
