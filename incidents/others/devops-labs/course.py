"""One look and one service restart rule for every Linux lab."""

import hashlib
import io
import json
import os
import re
import subprocess
import sys
import tarfile
import time
from collections import Counter
from pathlib import Path

LAB = Path("/opt/labs/linux-lab")
# Debian's bus, logging, system services and periodic housekeeping. The lab also
# installs a service called systemd-telemetry, so a prefix test would miss it.
BASE = {
    "dbus",
    "rsyslog",
    "systemd-journald",
    "systemd-logind",
    "systemd-udevd",
    "systemd-timesyncd",
    "sysstat-collect",
    "sysstat-summary",
    "apt-daily",
    "apt-daily-upgrade",
    "logrotate",
    "e2scrub_all",
    "man-db",
}


def output(*args, **kwargs):
    return subprocess.check_output(args, text=True, **kwargs)


def services():
    rows = output("systemctl", "list-units", "--type=service", "--output=json")
    return {
        row["unit"]: row["sub"]
        for row in json.loads(rows)
        if row["unit"].removesuffix(".service") not in BASE
        and (row["sub"] == "running" or row["active"] in ("failed", "activating"))
    }


def wait_for_cron():
    # A minute job may not have fired yet, even after two identical looks at a booted machine.
    since = int(output("systemctl", "show", "cron.service", "-p", "ActiveEnterTimestampMonotonic", "--value"))
    if since:
        time.sleep(max(0, 65 - (time.monotonic() - since / 1_000_000)))


def restarted(units):
    # A running service may be between two crashes. Do not count unbounded retries.
    if not units:
        return []
    rows = output("systemctl", "show", "-p", "Id,NRestarts", *sorted(units))
    seen = []
    for row in rows.strip().split("\n\n"):
        props = dict(line.split("=", 1) for line in row.splitlines())
        if int(props["NRestarts"]):
            seen.append(props["Id"])
    return sorted(seen)


def pressure(units, root=Path("/sys/fs/cgroup/system.slice")):
    # Workers can be runnable between stalls. Keep facts about a finite MemoryHigh,
    # not the changing byte and event counts.
    found = {}
    for unit in sorted(units):
        group = root / unit
        try:
            limit = (group / "memory.high").read_text().strip()
            if limit != "max":
                events = dict(line.split() for line in (group / "memory.events").read_text().splitlines())
                swap = group / "memory.swap.current"
                found[unit] = {
                    "over": int((group / "memory.current").read_text()) > int(limit),
                    "throttled": int(events["high"]) > 0,
                    "swapped": swap.exists() and int(swap.read_text()) > 0,
                }
        except FileNotFoundError:  # failed services may have no cgroup
            continue
    return found


def processes(root=Path("/proc")):
    counts = Counter()
    blocked = set()
    zombies = False
    for path in root.glob("[0-9]*"):
        if path.name == str(os.getpid()):
            continue
        try:
            status = (path / "stat").read_text().rsplit(")", 1)[1].split()[0]
            if status == "Z":
                zombies = True
                continue
            args = (path / "cmdline").read_bytes().decode().split("\0")
            name = Path(args[0]).name
            if name in ("python3", "bash", "sh") and len(args) > 1:
                name += " " + args[1]
            if name and name not in ("date", "hostname", "sleep"):
                counts[name] += 1
                if status == "D":
                    blocked.add(name)
        except (FileNotFoundError, ProcessLookupError):
            continue
    return {"running": counts, "blocked": sorted(blocked), "zombies": zombies}


def inside(host):
    # Run from stdin so the observer adds no file. DNS has no systemd.
    state = {}
    if host != "lnx-dns":
        for _ in range(90):
            status = subprocess.run(["systemctl", "is-system-running"], capture_output=True, text=True)
            if status.stdout.strip() in ("running", "degraded"):
                break
            time.sleep(1)
        else:
            raise RuntimeError(f"{host} did not boot")
        wait_for_cron()
        state["services"] = services()
        state["auto_restarted"] = restarted(state["services"])
        state["memory_pressure"] = pressure(state["services"])
    state.update(processes())
    state["input"] = output("iptables", "-S", "INPUT").splitlines()
    for mount in ("/data", "/var/lib/app/sessions", "/srv/uploads"):
        if os.path.ismount(mount):
            disk = os.statvfs(mount)
            state[mount] = {"files": len(os.listdir(mount)), "half_free": disk.f_bavail * 2 > disk.f_blocks}
    return state


def interesting(path):
    # Keep static evidence, omit live logs, caches, timer stamps and dated cron output.
    if path.startswith("/var/log/"):
        return path.endswith((".log.1", "/audit.log"))
    return not path.startswith(
        (
            "/run/",
            "/var/cache/",
            "/var/lib/systemd/",
            "/var/lib/rsyslog/",
            "/var/lib/logrotate/",
            "/var/backups/db/",
            "/var/lib/rotate/last-run",
        )
    )


def file_digests(changes):
    # Keep separate digests so a mismatch says which part changed.
    groups = {}
    for path, row in changes.items():
        groups.setdefault(path.split("/")[1], {})[path] = row
    # Debian's daily apt timer adds two files. Docker marks their parents changed too.
    var = groups.get("var", {})
    for path in ("/var/lib/apt/daily_lock", "/var/backups/apt.extended_states.0"):
        row = var.get(path, [])
        if len(row) == 6 and row[:5] == ["A", 0o644, 0, 0, ""]:
            del var[path]
            parent = path.rsplit("/", 1)[0]
            if var.get(parent) == ["C", 0o755, 0, 0, ""] and not any(p.startswith(parent + "/") for p in var):
                del var[parent]
    digests = {}
    for name, rows in groups.items():
        if not rows:
            continue
        # A power cut can leave Docker's empty mount directory behind. Keep any contents.
        if re.fullmatch(r"\.pivot_root[0-9]+", name) and rows == {f"/{name}": ["A", 0o700, 0, 0, ""]}:
            continue
        digests[name] = hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()
    return digests


def files(host):
    changes = {}
    for line in output("docker", "diff", host).splitlines():
        kind, path = line.split(" ", 1)
        if interesting(path):
            changes[path] = [kind]
    # Export sees the layer even for a stopped container and beneath a tmpfs mount.
    with subprocess.Popen(["docker", "export", host], stdout=subprocess.PIPE) as export:
        with tarfile.open(fileobj=export.stdout, mode="r|", bufsize=1 << 20) as archive:
            for entry in archive:
                path = "/" + entry.name.rstrip("/")
                if path not in changes:
                    continue
                row = changes[path]
                row.extend([entry.mode, entry.uid, entry.gid, entry.linkname])
                if entry.isfile():
                    data = archive.extractfile(entry).read()
                    if path.startswith("/var/spool/cron/crontabs/"):
                        data = re.sub(rb"^# .*?\n", b"", data, flags=re.M)
                    row.append(hashlib.sha256(data).hexdigest())
        export.stdout.read()
        if export.wait():
            raise RuntimeError(f"cannot export {host}")
    digests = file_digests(changes)
    # Docker keeps these two files outside the writable layer.
    for path in ("/etc/hosts", "/etc/resolv.conf"):
        data = subprocess.check_output(["docker", "cp", f"{host}:{path}", "-"])
        with tarfile.open(fileobj=io.BytesIO(data)) as archive:
            digests[path] = hashlib.sha256(archive.extractfile(archive.next()).read()).hexdigest()
    return digests


def checks():
    # Only in the discarded room. Some checks delete files, start services or log in.
    result = subprocess.run([LAB / "lab", "verify"], capture_output=True, text=True)
    lines = re.findall(r"^  ([✔✘]) (.+)$", result.stdout, re.M)
    answers = {title: mark == "✔" for mark, title in lines}
    current = (LAB / ".state/current").read_text().strip()
    script = (LAB / "scenarios" / current / ".lab/verify.sh").read_text()
    if len(answers) != len(re.findall(r"^check(?:_eventually)? ", script, re.M)) or result.returncode != int(
        not all(answers.values())
    ):
        raise RuntimeError(f"incomplete verification: {result.stdout[-300:]}")
    return answers


def inspect_host(host, action):
    command = ("docker", "exec", "-i", host, "python3", "-", action, host)
    return json.loads(output(*command, input=Path(__file__).read_text()))


def course(action):
    if action == "checks":
        return checks()
    hosts = output("docker", "ps", "-a", "--format", "{{.Names}}").splitlines()
    if "lnx-srv" not in hosts:
        raise RuntimeError("missing server")
    state = {}
    for host in ("lnx-srv", "lnx-client", "lnx-dns"):
        if host not in hosts:
            continue
        running = output("docker", "inspect", "-f", "{{.State.Running}}", host).strip() == "true"
        if action == "restart":
            if running and host != "lnx-dns":
                units = inspect_host(host, "units")
                if units:
                    subprocess.run(["docker", "exec", host, "systemctl", "restart", *sorted(units)])
            continue
        here = state[host] = {"up": running}
        if running:
            here.update(inspect_host(host, "inside"))
        here["files"] = files(host)
    return state


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "inside":
        print(json.dumps(inside(sys.argv[2])))
    elif action == "units":
        print(json.dumps(services()))
    else:
        print(json.dumps(course(action), sort_keys=True))
