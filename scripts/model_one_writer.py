"""Replay the blind test with the shop's connection in memory and orders on disk."""

import asyncio
import json
from pathlib import Path

from turning_point import check, learn
from turning_point.engine import Result
from turning_point.engine.fake import FakeEngine, State

SOURCE = Path(__file__).resolve().parents[1] / "incidents/failover/incident-thin.toml"
MOVES = check.read(SOURCE.read_text())["moves"]
PROMOTE, STOP, START, RECONNECT, WAIT = MOVES


class Cluster(FakeEngine):
    members = ("primary", "standby", "app")


def cluster(kept: bool) -> Cluster:
    def boot(state: State) -> None:
        first = not state.disk
        state.disk.setdefault("promoted", False)
        state.memory.update(primary=True, held=first and kept)

    def shell(state: State, command: str, user: str) -> Result:
        memory, disk = state.memory, state.disk
        if command == PROMOTE:
            if not disk["promoted"]:
                disk.update(promoted=True, orders="primary" if memory["held"] else "standby")
        elif command == STOP:
            memory.update(primary=False, held=False)
        elif command == START:
            memory.update(primary=True, held=False)
        elif command == RECONNECT:
            memory["held"] = False
        elif command == "grade":
            passed = disk.get("orders") == "standby" and not memory["primary"]
            return Result(int(not passed), "")
        else:
            assert command in (WAIT, "quiet")
        return Result(0, "")

    return Cluster(boot, shell)


async def replay(kept: bool) -> learn.Learned:
    engine = cluster(kept)
    given = dict(name="shop", moves=MOVES, state="false", settled="quiet", passes="grade")
    result = await learn.learn(engine, check.incident(given, hide_state=True), rooms=6, extra=1, repeats=2)
    assert not engine.rooms and not engine.moments
    assert result.table.machines == 3 * engine.made
    return result


if __name__ == "__main__":
    for kept in (True, False):
        result = asyncio.run(replay(kept))
        print("kept" if kept else "restarted", json.dumps(result.certificate, indent=2))
        print(check.report(result.table))
        for row in result.table.positions:
            print(row.id, row.passes, *row.after.values(), row.after_cut)
