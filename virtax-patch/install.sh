#!/usr/bin/env bash
# Use only on the empty single-node cluster from scripts/install-virtax.sh, and throw that cluster away afterwards.
# There is no way back: the patched programs raise the cluster to rules 16, which 0.1.28 does not know.
# And never give it 0.1.29 or later: their rules 16 are other rules.
set -euo pipefail
cd "$(dirname "$0")/.."
bin=/usr/local/bin
unit=virtax-worker.service
control=virtax-control.service
ingress=virtax-ingress.service # it applies the cluster's changes too, so without it the rules stay as they are
source_dir=$PWD/runs/clock/bin
(cd "$source_dir" && sha256sum --check SHA256SUMS)
: "${ROOM_IMAGE:?Run scripts/room-image.sh FOLDER first}" "${ROOM_USER:?}" "${ROOM_TOKEN:?}"
: "${VIRTAX_API:?Run scripts/install-virtax.sh first}" "${VIRTAX_API_KEY:?}"

# KillMode=process leaves the spare VMMs running across a worker restart.
# Follow installer/node/install-node.sh. Never end a VMM holding a machine.
empty() {
    sudo python3 - <<'PY'
import fcntl, json, pathlib, struct
held = pathlib.Path("/var/lib/virtax/worker/held.json")
machines = json.loads(held.read_text()) if held.exists() else {}
with open("/dev/virtax-control", "r+b", buffering=0) as control:
    buf = bytearray(40)
    fcntl.ioctl(control, (3 << 30) | (40 << 16) | (ord("x") << 8) | 12, buf)
regions = struct.unpack("<5Q", buf)[4]
if machines != {} or regions or any(pathlib.Path("/sys/class/net").glob("virtax-x*")):
    raise SystemExit(f"Worker still holds machines or devices ({len(machines)} machines, {regions} regions)")
PY
}
sudo systemctl is-active "$unit"
# The worker can release the last machine just after the API reports it gone.
for _ in {1..15}; do
    if empty 2>/dev/null; then break; fi
    sleep 1
done
empty
sudo systemctl stop "$unit" "$ingress" "$control"
trap 'sudo systemctl start "$control" "$ingress" "$unit"' EXIT
empty
if pgrep -x virtax-vmm >/dev/null; then
    sudo systemctl kill --kill-whom=all --signal=SIGTERM "$unit" || echo "Checking for remaining VMMs"
    for _ in {1..100}; do pgrep -x virtax-vmm >/dev/null || break; sleep 0.1; done
    if pgrep -a -x virtax-vmm; then echo "Old VMMs still running"; exit 1; fi
fi
for name in virtax-control virtax-ingress virtax-vmm virtax-worker; do
    sudo install -m 755 "$source_dir/$name" "$bin/$name.clock"
done
for name in virtax-control virtax-ingress virtax-vmm virtax-worker; do
    sudo mv -f "$bin/$name.clock" "$bin/$name"
    sudo sha256sum "$bin/$name"
done
# Virtax raises its rules once all nodes have known the new ones for an hour, so that one can still go back.
# This cluster is thrown away.
if ! sudo grep -q '^raise_after' /etc/virtax/control.toml; then
    sudo sed -i '0,/^\[common\]$/s//[common]\nraise_after = 5/' /etc/virtax/control.toml
fi
sudo systemctl start "$control" "$ingress" "$unit"
trap - EXIT
# The single-node installer configures spare VMMs. Wait for the new pool.
for _ in {1..60}; do
    if pgrep -x virtax-vmm >/dev/null; then break; fi
    sleep 1
done
sudo systemctl is-active "$unit"
spares=$(pgrep -x virtax-vmm) || { echo "No new VMM within 60 seconds"; exit 1; }
pid=$(systemctl show -p MainPID --value "$unit")
sudo cmp "$source_dir/virtax-worker" "/proc/$pid/exe"
sudo cmp "$source_dir/virtax-control" "/proc/$(systemctl show -p MainPID --value "$control")/exe"
sudo cmp "$source_dir/virtax-ingress" "/proc/$(systemctl show -p MainPID --value "$ingress")/exe"
echo "Verified worker PID $pid"
# Verify the executable of every VMM while a newly booted guest answers.
uv run --no-sync python - <<'PY'
import asyncio, os, subprocess
from turning_point.engine.virtax import Shape, VirtaxEngine

async def smoke():
    # Any image will do: its own first program is not started.
    shape = Shape(command=["sleep"], args=["infinity"])
    engine = VirtaxEngine(shape, credentials=(os.environ["ROOM_USER"], os.environ["ROOM_TOKEN"]))
    try:
        room = await engine.start(os.environ["ROOM_IMAGE"])
        result = await room.run("uname -m", user="root")
        if result.code or result.output.strip() != "x86_64":
            raise SystemExit(f"{room.id} did not answer as x86-64: {result}")
        pids = subprocess.check_output(["pgrep", "-x", "virtax-vmm"], text=True).split()
        for pid in pids:
            subprocess.run(["sudo", "cmp", "runs/clock/bin/virtax-vmm", f"/proc/{pid}/exe"], check=True)
        print(f"Machine {room.id} answered. Verified VMM PIDs {pids}.")
        for _ in range(60):
            version = await engine.client.cluster.version()
            if version.rules >= 16:
                break
            await asyncio.sleep(1)
        else:
            raise SystemExit(f"The cluster does not raise its rules: {version}")
        print(f"The cluster applies rules {version.rules}")
    finally:
        await engine.close()

asyncio.run(smoke())
PY
