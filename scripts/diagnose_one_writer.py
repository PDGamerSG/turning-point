"""Learn one openly named shop and say what is in flight. This is no blind trial and never counts as one."""

from __future__ import annotations

import asyncio
import faulthandler
import io
import json
import os
import sys
import tempfile
import time
from pathlib import Path

from prove_learn_group import ids, runbook
from prove_one_writer import prepare, source_book

from turning_point import check, learn
from turning_point.engine.apart import ApartEngine
from turning_point.engine.base import to_the_end
from turning_point.engine.group import GroupRoom
from turning_point.engine.virtax import Shape, VirtaxEngine

QUIET = 240
began = time.monotonic()
last = [began]
flying: dict[int, tuple[str, float]] = {}
done: list[float] = []
counts: list[dict] = []


def say(text: str) -> None:
    print(f"{time.monotonic() - began:8.1f} {text}", flush=True)


def instrument(names: dict[str, str]) -> None:
    short = {run: say_.split()[0] + say_.split()[-1][:1] for run, say_ in names.items()}
    usual = learn._Copies._try

    async def timed(self, point, work, what, *, cut=False):
        if self.counts not in counts:
            counts.append(self.counts)
        for run in names:
            what = what.replace(f"`{run}`", short[run])
        key = id(asyncio.current_task())
        start = time.monotonic()
        flying[key] = (what, start)
        try:
            answer = await usual(self, point, work, what, cut=cut)
        finally:
            flying.pop(key, None)
        last[0] = time.monotonic()
        done.append(last[0] - start)
        say(f"{last[0] - start:6.1f}s {what} = {answer[1] if what.startswith('grading') else 'saved'}")
        return answer

    learn._Copies._try = timed
    run = GroupRoom.run

    async def told(self, command, **given):
        answer = await run(self, command, **given)
        if "pace.XXXXXX" in command:
            say(f"       {answer.code}: {' / '.join(answer.output.split(chr(10)))}")
        return answer

    GroupRoom.run = told


def pressure() -> str:
    """How much of the last minute some task of the host waited for each."""
    lines = {one: Path("/proc/pressure", one).read_text().split()[2] for one in ("cpu", "io", "memory")}
    return " ".join(f"{one} {avg60.partition('=')[2]}%" for one, avg60 in lines.items())


async def watch() -> None:
    dumps = 0
    while True:
        await asyncio.sleep(60)
        now = time.monotonic()
        flight = "; ".join(f"{what} {now - at:.0f}s" for what, at in flying.values())
        disk = os.statvfs("/")
        say(
            f"-- {len(done)} done, {counts[0]['machines'] if counts else 0} machines, "
            f"{disk.f_bavail * disk.f_frsize >> 30} GiB free, waiting for {pressure()}, in flight: {flight}"
        )
        if now - last[0] > QUIET:
            dumps += 1
            say("STALL")
            for task in asyncio.all_tasks():
                text = io.StringIO()
                asyncio.print_call_graph(task, file=text)
                print(text.getvalue(), flush=True)
            faulthandler.dump_traceback(file=sys.stdout, all_threads=True)
            pool = await asyncio.create_subprocess_shell(
                "df -h; free -m; sudo journalctl --no-pager --since '-12 min' "
                "-u virtax-worker -u virtax-storage -u virtax-control | grep -v ' sizes ' | tail -150"
            )
            await pool.wait()
            last[0] = now
            if dumps == 2:
                say("Two quiet spells. Ended, so that this log can be read.")
                os._exit(3)


async def main(kind: str, rooms: str) -> int:
    source = source_book()
    login = (os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"])
    one = VirtaxEngine(Shape(memory=384 << 20), at_once=9, credentials=login, keep_clock=True)
    engine = ApartEngine(one, source["machines"], at_once=9)
    try:
        await engine.rules_known()
        group = ids(await prepare(engine, source, kind, {}))
        say(f"set up: {kind}")
        instrument(source["names"])
        watcher = asyncio.create_task(watch())
        try:
            with tempfile.TemporaryDirectory() as folder:
                book, out = Path(folder, "book.toml"), Path(folder, "answer.json")
                book.write_text(runbook(source))
                args = [str(book), "--own-network", "--see", "nothing", "--rooms", rooms, "--out", str(out)]
                for role, machine in group.items():
                    args += ["--machine", f"{role}={machine}"]
                # Without the sign-in, exactly as in the trial.
                code = await learn.main(args)
                say(f"exit {code}")
                if out.exists():
                    Path("runs/one-writer").mkdir(parents=True, exist_ok=True)
                    Path("runs/one-writer/open.json").write_text(out.read_text())
                    print(json.dumps(json.loads(out.read_text())["certificate"], indent=1))
        finally:
            watcher.cancel()
        return code
    finally:
        await to_the_end(engine.close())


if __name__ == "__main__":
    check.started(lambda: main(*sys.argv[1:]))
