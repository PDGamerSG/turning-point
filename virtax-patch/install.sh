#!/usr/bin/env bash
# Use only on the empty single-node cluster from scripts/install-virtax.sh.
set -euo pipefail
cd "$(dirname "$0")/.."
bin=/usr/local/bin
backup=/var/lib/virtax/clock-original
unit=virtax-worker.service
control=virtax-control.service
mode=${1:-install}
case $mode in
    install)
        source_dir=$PWD/runs/clock/bin
        (cd "$source_dir" && sha256sum --check SHA256SUMS)
        : "${ROOM_IMAGE:?Run scripts/room-image.sh incidents/restic first}" "${ROOM_USER:?}" "${ROOM_TOKEN:?}"
        : "${VIRTAX_API:?Run scripts/install-virtax.sh first}" "${VIRTAX_API_KEY:?}"
        ;;
    restore)
        source_dir=$backup
        sudo test -f "$backup/SHA256SUMS" || { echo "No original binaries saved"; exit 1; }
        sudo sh -c 'cd "$1" && sha256sum --check SHA256SUMS' sh "$backup"
        ;;
    *) echo "usage: $0 [install|restore]" >&2; exit 2 ;;
esac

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
if [[ $mode == install ]]; then sudo systemctl is-active "$unit"; fi
# The worker can release the last machine just after the API reports it gone.
for _ in {1..15}; do
    if empty 2>/dev/null; then break; fi
    sleep 1
done
empty
if [[ $mode == install ]] && ! sudo test -e "$backup"; then
    sudo install -d -m 700 "$backup"
    sudo cp -p "$bin"/virtax-{worker,vmm,control} "$backup/"
    sudo sh -c 'cd "$1" && sha256sum virtax-worker virtax-vmm virtax-control > SHA256SUMS' sh "$backup"
fi
if [[ $mode == install ]]; then
    sudo sh -c 'cd "$1" && sha256sum --check SHA256SUMS' sh "$backup"
fi
sudo systemctl stop "$unit" "$control"
trap 'sudo systemctl start "$control" "$unit"' EXIT
empty
if pgrep -x virtax-vmm >/dev/null; then
    sudo systemctl kill --kill-whom=all --signal=SIGTERM "$unit" || echo "Checking for remaining VMMs"
    for _ in {1..100}; do pgrep -x virtax-vmm >/dev/null || break; sleep 0.1; done
    if pgrep -a -x virtax-vmm; then echo "Old VMMs still running"; exit 1; fi
fi
for name in virtax-control virtax-vmm virtax-worker; do
    sudo install -m 755 "$source_dir/$name" "$bin/$name.clock"
done
for name in virtax-control virtax-vmm virtax-worker; do
    sudo mv -f "$bin/$name.clock" "$bin/$name"
    sudo sha256sum "$bin/$name"
done
sudo systemctl start "$control" "$unit"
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
echo "Verified worker PID $pid"
if [[ $mode == restore ]]; then
    for spare in $spares; do sudo cmp "$source_dir/virtax-vmm" "/proc/$spare/exe"; done
    echo "Verified the original VMMs"
    exit 0
fi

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
    finally:
        await engine.close()

asyncio.run(smoke())
PY
