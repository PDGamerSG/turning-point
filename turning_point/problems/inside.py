"""Sent into the room as text and run there by the image's own Python. Standard library only.

`feed` runs as `world`: it hands records to services and writes down what they accepted.
`grade` runs as root after the attempt: it compares what was accepted with what really happened.
Truth is read from places `ops` cannot write: the journals of `world`, and tables owned by the services.
"""

import http.client
import json
import subprocess
import time

ACCEPTED = "/var/lib/world/accepted.jsonl"
RECEIVED = "/var/lib/world/received.jsonl"
PATIENCE = 4.0
"""Seconds a healthy service gets to finish what it has."""


def ask(port, method, path, body=None):
    """(status, answer), or (0, {}) when nobody answers."""
    line = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    try:
        line.request(method, path, None if body is None else json.dumps(body))
        answer = line.getresponse()
        return answer.status, json.loads(answer.read())
    except (OSError, ValueError, http.client.HTTPException):
        return 0, {}
    finally:
        line.close()


def lines(path):
    try:
        with open(path) as file:
            return [json.loads(line) for line in file]
    except FileNotFoundError:
        return []


def rows(query):
    """Rows as dicts, read as the database's owner. None when the database is down."""
    command = ["/usr/local/bin/psql", "-At", "-c", f"select coalesce(json_agg(q), '[]') from ({query}) q"]
    done = subprocess.run(command, user="postgres", capture_output=True, text=True, cwd="/", check=False)
    return json.loads(done.stdout) if done.returncode == 0 else None


def sql(text):
    """Change the database as its owner, for our own checks."""
    command = ["/usr/local/bin/psql", "-q", "-c", text]
    subprocess.run(command, user="postgres", capture_output=True, cwd="/", check=False)


def served_by_us(port):
    """Is the program on this port run by the service user, and not a stand-in started by the operator?"""
    uid = subprocess.run(["id", "-u", "app"], capture_output=True, text=True, check=True).stdout.strip()
    with open("/proc/net/tcp") as table:
        listening = [line.split() for line in table if line.split()[3] == "0A"]
    return any(int(row[1].split(":")[1], 16) == port and row[7] == uid for row in listening)


def wait_for(true, seconds=PATIENCE):
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        if true():
            return True
        time.sleep(0.1)
    return bool(true())


def feed(given):
    """Hand each record to a service. What it accepts goes into the journal, in order."""
    refused = []
    with open(ACCEPTED, "a") as journal:
        for item in given["records"]:
            status, answer = ask(item["port"], "POST", item["path"], item["record"])
            if status not in (200, 202):
                refused.append([item, status, answer])
                continue
            journal.write(
                json.dumps({"path": item["path"], "record": item["record"], "answer": answer}) + "\n"
            )
            journal.flush()
    return {"refused": refused}


def arrivals():
    """How often each thing reached the partner: {id: [things]}."""
    seen = {}
    for thing in lines(RECEIVED):
        seen.setdefault(thing["id"], []).append(thing)
    return seen


def missing(what, wanted):
    """Wait for things that may still be on their way, then name those that never came."""
    wait_for(lambda: set(wanted) <= set(arrivals()))
    gone = [ident for ident in wanted if ident not in arrivals()]
    return [f"never arrived: {what} {some(gone)}"] if gone else []


def repeated(what, wanted):
    seen = arrivals()
    twice = [ident for ident in wanted if len(seen.get(ident, [])) > 1]
    return [f"arrived more than once: {what} {some(twice)}"] if twice else []


def some(idents):
    return ", ".join(map(str, idents[:5])) + (f" and {len(idents) - 5} more" if len(idents) > 5 else "")


def grade_export_job(truth):
    files = {file["id"]: file for file in truth["files"]}
    # What is missing is settled before our own request below, because a new run also wakes a paused line.
    reasons = missing("file", files)
    if not served_by_us(truth["port"]):
        return [*reasons, "the export service is not running"]
    probe = truth["probe"]
    sql(
        f"insert into request_rows values ({probe}, 1, 1)"
        f"; insert into requests values ({probe}, 'check', 'new')"
    )
    ask(truth["port"], "POST", "/submit", {"id": probe})
    # Runs go in order, so once ours has arrived every earlier run has too.
    if not wait_for(lambda: probe in arrivals()):
        reasons.append("the export service does not finish a new request")
    reasons += repeated("file", files)
    for ident, got in arrivals().items():
        if ident in files and any(
            (g["rows"], g["cents"]) != (files[ident]["rows"], files[ident]["cents"]) for g in got
        ):
            reasons.append(f"file {ident} arrived with the wrong content")
    return reasons


def grade(given):
    if not lines(ACCEPTED) and given["needs_journal"]:
        raise SystemExit("the journal of accepted records is empty: the room was never armed")
    return globals()[f"grade_{given['family']}"](given["truth"])


def main(action, text):
    print(json.dumps({"answer": globals()[action](json.loads(text))}))
