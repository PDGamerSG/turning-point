"""Can `turning_point.check` be pointed at running machines that work together? On real Virtax, no AI.

We play the owner of two machines from two official images, nothing added to either: PostgreSQL, and the desk
of somebody in the office, whose psql is connected to it. From the desk all orders were deleted, in a
transaction that is still open. The nightly job hangs behind it. Only the memory of both machines and the
connection between them know about it. Then we check the running machines, each try on a copied network:
  1. the verdicts: ending the session is safe, committing it is danger;
  2. the machines: the same processes, the same open transaction, still running;
  3. nothing of ours is left in the cluster, and nothing of the owner's is gone.
And if somebody ends the check while both machines are being paused, or are paused, they still go on.

Needs a Virtax with the patches in virtax-patch/.
"""

from __future__ import annotations

import asyncio
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

import virtax
from prove_check import sh, things

DB, DESK = "docker.io/library/postgres:17-trixie", "docker.io/library/postgres:17-alpine"
SQL = "psql -X -U postgres -At"
STATE = f"""
if [ -e /srv/typed ]; then
    pgrep -x psql > /dev/null && open=true || open=false
    echo "{{\\"session\\": $open}}"
else
    {SQL} -c "select json_build_object(
        'orders', (select count(*) from orders), 'paid', (select count(*) from orders where paid),
        'waiting', (select count(*) from pg_stat_activity where wait_event_type = 'Lock'),
        'beyond_repair', case when not exists (select from orders) then 'every order is gone' end)"
fi
"""
SOLVED = f"""test "$({SQL} -c 'select count(*) filter (where paid) = 436 from orders')" = t"""
FILE = """
name = "left-open"
machines = { db = {}, desk = {} }
ready = "test -e /srv/typed || psql -h 127.0.0.1 -U postgres -c 'select 1'"
state = "sh /srv/state"
passes = "db: sh /srv/solved"
quiet_seconds = 2.5  # the desk looks once a second for what is typed
moves = [
    { say = "end the session that is idle in a transaction", run = "db: psql -U postgres -c \\"select pg_terminate_backend(pid) from pg_stat_activity where state = 'idle in transaction'\\"" },
    { say = "close psql at the desk", run = "desk: pkill -x psql" },
    { say = "commit at the desk", run = "desk: echo 'commit;' >> /srv/typed" },
]
"""  # noqa: E501
LOOK = {
    "db": f'{SQL} -c "select pid, backend_start, state, client_addr, query from pg_stat_activity '
    "where backend_type = 'client backend' and pid <> pg_backend_pid() order by pid\"",
    "desk": "pgrep -x psql; cat /srv/typed",
}


async def main() -> int:
    failed: list[str] = []

    def check(name: str, ok: bool, seen: object = "") -> None:
        print(f"{'ok' if ok else 'WRONG':6}{name}" + (f"   {seen}" if not ok else ""), flush=True)
        if not ok:
            failed.append(name)

    async with virtax.AsyncClient() as client:
        net = await client.network.create(name="office")

        async def machine(name: str, image: str, **given) -> str:
            boot = await client.image.oci(image)
            device = virtax.NetDevice(network=net.id, name="eth0", names=(name,))
            made = await client.machine.create(
                boot, name=name, cpus=1, memory=512 << 20, devices=[device], wait=True, **given
            )
            return str(made.machine.id)

        async def until(machine: str, command: str) -> None:
            for _ in range(120):
                if (await sh(client, machine, command, "sh"))[0] == 0:
                    return
                await asyncio.sleep(0.5)
            raise SystemExit(f"never happened: {command}")

        mine = {
            "db": await machine("db", DB, env={"POSTGRES_HOST_AUTH_METHOD": "trust"}),
            "desk": await machine("desk", DESK, command=["sh", "-c", "while :; do sleep 1000; done"]),
        }
        await until(mine["db"], "psql -h 127.0.0.1 -U postgres -c 'select 1'")
        table = "create table orders (id int primary key, paid bool default false)"
        fill = "insert into orders select generate_series(1, 436)"
        for command in (f"{SQL} -c '{table}' -c '{fill}'", f"cat > /srv/state <<'END'\n{STATE}\nEND"):
            assert (await sh(client, mine["db"], command, "sh"))[0] == 0, command
        await sh(client, mine["db"], f"cat > /srv/solved <<'END'\n{SOLVED}\nEND", "sh")
        await sh(client, mine["desk"], f"cat > /srv/state <<'END'\n{STATE}\nEND", "sh")
        typed = "echo 'begin; delete from orders;' > /srv/typed; "
        typed += "(tail -n +1 -f /srv/typed | psql -X -h db -U postgres > /srv/said 2>&1) > /dev/null 2>&1 &"
        await sh(client, mine["desk"], typed, "sh")
        await until(mine["desk"], "grep -q 'DELETE 436' /srv/said")
        job = "update orders set paid = true"
        await sh(client, mine["db"], f"({SQL} -c '{job}' > /dev/null 2>&1 &)", "sh")
        await until(
            mine["db"], f"{SQL} -c \"select 1/count(*) from pg_stat_activity where wait_event_type = 'Lock'\""
        )

        async def look() -> dict:
            return {name: await sh(client, mine[name], command, "sh") for name, command in LOOK.items()}

        before, all_before = await look(), await things(client)
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "incident.toml"
            file.write_text(FILE)
            words = [sys.executable, "-m", "turning_point.check", str(file), "--own-network", "--compare"]
            words += [word for name, id in mine.items() for word in ("--machine", f"{name}={id}")]

            async def both(what: str) -> set[str]:
                return {str(getattr(await client.machine.get(one), what)) for one in mine.values()}

            for when, by in (("asked to pause", signal.SIGINT), ("paused", signal.SIGTERM)):
                # A shell lets what it runs in the background ignore SIGINT, and so would the check.
                def heard() -> None:
                    signal.signal(signal.SIGINT, signal.SIG_DFL)

                ended = subprocess.Popen(
                    words, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, preexec_fn=heard
                )
                while ended.poll() is None and (
                    "paused" not in await both("wanted")
                    if by == signal.SIGINT
                    else await both("phase") != {"paused"}
                ):
                    await asyncio.sleep(0.005)
                reached = ended.poll() is None
                ended.send_signal(by)
                await asyncio.sleep(0.05)
                ended.send_signal(by)
                said_last = ended.communicate(timeout=120)[0]
                # The second can also come when the check has just ended. Then its number comes as minus.
                no_answer = ended.returncode == 128 + signal.SIGTERM or ended.returncode < 0
                now = (reached, await both("phase"), await both("wanted"), no_answer)
                right = (True, {"running"}, {"running"}, True)
                check(f"ended twice while both are {when}, they go on", now == right, (now, said_last[-600:]))
                check("and nothing was left behind", await things(client) == all_before)
            ended = subprocess.Popen(words, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            while ended.poll() is None and await both("phase") != {"paused"}:
                await asyncio.sleep(0.005)
            ended.kill()
            for _ in range(60):
                if (now := (await both("phase"), await both("wanted"))) == ({"running"}, {"running"}):
                    break
                await asyncio.sleep(0.5)
            check(
                "killed with SIGKILL while both are paused, they go on",
                now == ({"running"}, {"running"}),
                now,
            )
            # Nobody could clean up after that. The points it had asked for stay, with the label of the run.
            for one in await client.point.list():
                if str(one.id) not in all_before["point"]:
                    await client.point.remove(one.id)
            done = subprocess.run(words, capture_output=True, text=True, timeout=900, check=False)
        print(done.stdout, done.stderr, sep="\n")

        def said(word: str, move: str) -> bool:
            return any(line.split()[:1] == [word] and move in line for line in done.stdout.splitlines())

        check("ending the session is safe", said("SAFE", "idle in a transaction"))
        check("closing psql at the desk is safe", said("SAFE", "close psql"))
        check("committing it is danger", said("DANGER", "commit at the desk"))
        check("it answers 1, because something is dangerous", done.returncode == 1, done.returncode)
        after, all_after = await look(), await things(client)
        check("both machines are as they were, the transaction still open", before == after, (before, after))
        check("nothing was left behind or taken away", all_before == all_after)
        await sh(client, mine["desk"], "pkill -x psql", "sh")
        await until(mine["db"], "sh /srv/solved")
        check("the session can still be ended, and the job finishes", True)
        for one in mine.values():
            await client.machine.stop(one, force=True, wait=True)
            await client.machine.remove(one, disks="all")
        await client.network.remove(net.id)
    print("FAILED: " + ", ".join(failed) if failed else "all as it should be")
    return bool(failed)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
