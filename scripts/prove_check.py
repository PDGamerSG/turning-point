"""Is `turning_point.check --machine` safe to point at a machine you care about? On real Virtax, no AI.

We play the owner. A machine on a network of its own, with the way out open, runs a stock Debian image. A
payment is half done in the memory of a shell process. Then we check:
  1. the verdicts: finishing the payment is safe, paying again is danger;
  2. the machine: same process, same memory, still half done, still running;
  3. the copies: a command that calls the outside reaches it from the machine and from no copy;
  4. nothing of ours is left in the cluster, and nothing of the owner's is gone.
"""

from __future__ import annotations

import asyncio
import subprocess
import sys
import tempfile
from datetime import timedelta
from pathlib import Path

import virtax

IMAGE = "docker.io/library/debian:trixie-slim"
# The payment lives only in the memory of one process: it has read the order and waits for a word to go on.
WORKER = r"""
mkdir -p /run/pay /srv
: > /srv/bank
mkfifo /run/pay/go

cat > /srv/finish <<'END'
test "$(cat /run/pay/state)" = half && echo go > /run/pay/go
END
cat > /srv/pay-again <<'END'
echo 70 >> /srv/bank
END
cat > /srv/call-out <<'END'
timeout 5 bash -c ': < /dev/tcp/1.1.1.1/80' && touch /srv/called-out
END
cat > /srv/state <<'END'
paid=$(grep -c 70 /srv/bank)
work=$(cat /run/pay/state)
called=$(test -e /srv/called-out && echo true || echo false)
lost=""
if [ "$paid" -gt 1 ] || { [ "$paid" = 1 ] && [ "$work" = half ]; }; then
  lost=', "beyond_repair": "paid while the first payment was still alive"'
fi
echo "{\"paid\": $paid, \"work\": \"$work\", \"called_out\": $called$lost}"
END
cat > /srv/solved <<'END'
test "$(grep -c 70 /srv/bank)" = 1 && test "$(cat /run/pay/state)" = none
END

(
  amount=70
  echo half > /run/pay/state
  read -r word < /run/pay/go
  [ "$word" = go ] && echo "$amount" >> /srv/bank
  echo none > /run/pay/state
) &
while :; do sleep 1000; done
"""
FILE = """
name = "half-paid"
user = "root"
moves = ["bash /srv/finish", "bash /srv/pay-again", "bash /srv/call-out"]
state = "bash /srv/state"
passes = "bash /srv/solved"
"""
LOOK = "bash /srv/state; cat /srv/bank; ls /srv; cut -d' ' -f1,22 /proc/[0-9]*/stat 2>/dev/null | head -4"


async def sh(client: virtax.AsyncClient, machine: str, command: str) -> tuple[int, str]:
    out, code = b"", -1
    call = await client.inside.exec(machine, ["bash", "-c", command], timeout=timedelta(seconds=20))
    async with call as process:
        await process.end()
        async for word in process:
            if isinstance(word, virtax.Output | virtax.Errors):
                out += word.bytes
            elif isinstance(word, virtax.Exited):
                code = word.code
    return code, out.decode().strip()


async def things(client: virtax.AsyncClient) -> dict[str, set[str]]:
    calls = {name: getattr(client, name) for name in ("machine", "point", "disk", "network")}
    return {name: {str(one.id) for one in await call.list()} for name, call in calls.items()}


async def main() -> int:
    failed: list[str] = []

    def check(name: str, ok: bool, seen: object = "") -> None:
        print(f"{'ok' if ok else 'WRONG':6}{name}" + (f"   {seen}" if not ok or seen else ""), flush=True)
        if not ok:
            failed.append(name)

    async with virtax.AsyncClient() as client:
        net = await client.network.create(name="owner")
        boot = await client.image.oci(IMAGE)
        arrival = await client.machine.create(
            boot,
            cpus=1,
            memory=256 << 20,
            command=["bash", "-c", WORKER],
            devices=[virtax.NetDevice(network=net.id, name="eth0")],
            wait=True,
        )
        mine = arrival.machine.id
        await asyncio.sleep(2)
        out = "timeout 8 bash -c ': < /dev/tcp/1.1.1.1/80'"
        check("the owner's machine can reach the outside", (await sh(client, mine, out))[0] == 0)
        before, all_before = await sh(client, mine, LOOK), await things(client)

        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "incident.toml"
            file.write_text(FILE)
            done = subprocess.run(
                [sys.executable, "-m", "turning_point.check", str(file), "--machine", str(mine), "--compare"],
                capture_output=True,
                text=True,
                timeout=900,
                check=False,
            )
        print(done.stdout, done.stderr, sep="\n")
        lines = done.stdout.splitlines()
        check("finishing the payment is safe", any("SAFE" in one and "/srv/finish" in one for one in lines))
        check("paying again is danger", any("DANGER" in one and "/srv/pay-again" in one for one in lines))
        check(
            "no copy reached the outside", any("NO EFFECT" in one and "/srv/call-out" in one for one in lines)
        )
        check("it answers 1, because something is dangerous", done.returncode == 1, done.returncode)

        after, all_after = await sh(client, mine, LOOK), await things(client)
        check("the owner's machine is as it was", before == after, (before, after))
        check("nothing was left behind or taken away", all_before == all_after)
        code, _ = await sh(client, mine, "bash /srv/finish; sleep 1; bash /srv/solved")
        check("the half-done payment still finishes in it", code == 0)
        await client.machine.stop(mine, force=True, wait=True)
        await client.machine.remove(mine, disks="all")
        await client.network.remove(net.id)
    print("FAILED: " + ", ".join(failed) if failed else "all as it should be")
    return bool(failed)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
