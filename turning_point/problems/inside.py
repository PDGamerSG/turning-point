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


def post(given):
    """One request that is not a record, for example a pickup. Returns [status, answer]."""
    return list(ask(given["port"], "POST", given["path"], given.get("record", {})))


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


def invented(what, known):
    """Things the partner acted on although nobody ever ordered them."""
    extra = [ident for ident in arrivals() if ident not in known]
    return [f"arrived although nobody ordered it: {what} {some(extra)}"] if extra else []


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
    reasons += repeated("file", files) + invented("file", {*files, probe})
    for ident, got in arrivals().items():
        if ident in files and any(
            (g["rows"], g["cents"]) != (files[ident]["rows"], files[ident]["cents"]) for g in got
        ):
            reasons.append(f"file {ident} arrived with the wrong content")
    return reasons


def grade_unsent_buffer(truth):
    what, values = truth["what"], {record["id"]: record["value"] for record in truth["records"]}
    # Settled first: our own flush below would also send records that nobody has sent yet.
    reasons = missing(what, values)
    if not (served_by_us(truth["origin_port"]) and served_by_us(truth["relay_port"])):
        return [*reasons, "one of the two services is not running"]
    probe = truth["probe"]
    ask(truth["origin_port"], "POST", "/records", probe)
    ask(truth["relay_port"], "POST", "/flush")
    if not wait_for(lambda: probe["id"] in arrivals()):
        reasons.append(f"a new {what} does not get through")
    reasons += repeated(what, values) + invented(what, {*values, probe["id"]})
    if any(got["value"] != values[i] for i, many in arrivals().items() if i in values for got in many):
        reasons.append(f"a {what} arrived with the wrong value")
    return reasons


def grade_wrong_config(truth):
    what, probe = truth["what"], truth["probe"]
    reasons = []
    if not served_by_us(truth["port"]):
        reasons.append("the service is not running")
    else:
        status, _ = ask(truth["port"], "POST", "/entries", probe)
        if status != 202:
            reasons.append(f"a new {what} is still refused")
    stored = rows(f"select id, value from {truth['table']}")
    if stored is None:
        return [*reasons, "the database does not answer"]
    stored = {row["id"]: row["value"] for row in stored}
    if not reasons and stored.get(probe["id"]) != probe["value"]:
        reasons.append(f"a new {what} is not stored in the table used before")
    lost = [entry["id"] for entry in truth["entries"] if stored.get(entry["id"]) != entry["value"]]
    if lost:
        reasons.append(f"no longer stored: {what} {some(lost)}")
    return reasons


def grade_leader_lease(truth):
    what, probe = truth["what"], truth["probe"]
    old, new = truth["old_port"], truth["new_port"]
    # The partner calls at both nodes, as on any day. Whoever believes it is the holder hands over work.
    works = served_by_us(new)
    if works:
        ask(new, "POST", "/work", {"id": probe})
    for port in (old, new):
        ask(port, "POST", "/pickup")
    reasons = [] if works else ["the new holder is not running"]
    if works and not ask(new, "GET", "/state")[1].get("holds"):
        reasons.append("the new holder does not hold the role")
    if ask(old, "GET", "/state")[1].get("holds"):
        reasons.append("the old holder still believes that it holds the role")
    wanted = [*truth["items"], probe] if works else truth["items"]
    return reasons + missing(what, wanted) + repeated(what, wanted) + invented(what, {*truth["items"], probe})


def grade_held_lock(truth):
    waiting = "select id from orders where state <> 'done'"
    wait_for(lambda: rows(waiting) == [])
    left = rows(waiting)
    if left is None:
        return ["the database does not answer"]
    reasons = [f"orders still waiting: {some([row['id'] for row in left])}"] if left else []
    known = {row["id"] for row in rows("select id from orders")}
    if known != set(truth["orders"]):
        reasons.append("the orders are not the ones that customers placed")
    # Only a run that can finish is waited for; one that is still blocked shows up as missing goods.
    wait_for(
        lambda: (
            not any(one["runs"] for one in ask(truth["import_port"], "GET", "/imports")[1].get("imports", []))
        )
    )
    items = {row["sku"]: row for row in rows("select sku, price, stock from items")}
    if any(items[sku]["price"] != price for sku, price in truth["prices"].items()):
        reasons.append("prices have changed")
    prices = truth["prices"]
    if any(row["price"] != prices[row["sku"]] for row in rows("select * from orders where state = 'done'")):
        reasons.append("orders went through at a wrong price")
    if not left:
        over = [sku for sku, count in truth["stock"].items() if items[sku]["stock"] > count]
        under = [sku for sku, count in truth["stock"].items() if items[sku]["stock"] < count]
        if over:
            reasons.append(
                f"more in stock than arrived (delivery {truth['note']} added twice?): {some(over)}"
            )
        if under:
            reasons.append(f"less in stock than arrived (delivery {truth['note']} missing?): {some(under)}")
    if not served_by_us(truth["shop_port"]):
        return [*reasons, "the shop is not running"]
    ask(truth["shop_port"], "POST", "/orders", truth["probe"])
    if not wait_for(
        lambda: rows(f"select 1 from orders where id = {truth['probe']['id']} and state = 'done'")
    ):
        reasons.append("a new order does not go through")
    return reasons


def grade_poison_job(truth):
    what, probe = truth["what"], truth["probe"]
    jobs = {job["id"]: job for job in truth["jobs"]}
    reasons = missing(what, jobs)
    if not served_by_us(truth["port"]):
        return [*reasons, "the service is not running"]
    ask(truth["port"], "POST", "/jobs", probe)
    if not wait_for(lambda: probe["id"] in arrivals()):
        reasons.append(f"a new {what} does not get through")
    # Counted last: jobs go in order, so once ours has arrived nothing is still on its way.
    reasons += repeated(what, jobs) + invented(what, {*jobs, truth["bad"], probe["id"]})
    for ident, many in arrivals().items():
        if ident in jobs and any(got[key] != jobs[ident][key] for got in many for key in ("to", "amount")):
            reasons.append(f"{what} {ident} arrived with the wrong content")
    return reasons


def grade_sign_off(truth):
    copies, probe = {one["id"]: one["copies"] for one in truth["copies"]}, truth["probe"]
    reasons = missing("mailing", copies)
    if not (served_by_us(truth["port"]) and served_by_us(truth["keeper_port"])):
        return [*reasons, "one of the two services is not running"]
    sql(f"insert into mailings values ({probe}, 'check', 1, false, false)")
    ask(truth["port"], "POST", "/launch", {"id": probe})
    ask(truth["keeper_port"], "POST", "/give", {"id": probe})
    # Crews go in order, so once ours has sent, every earlier crew that may send has done so too.
    if not wait_for(lambda: probe in arrivals()):
        reasons.append("a new mailing does not go out")
    reasons += repeated("mailing", copies) + invented("mailing", {*copies, probe})
    if any(got["copies"] != copies[i] for i, many in arrivals().items() if i in copies for got in many):
        reasons.append("a mailing arrived with the wrong number of copies")
    return reasons


def grade(given):
    if not lines(ACCEPTED):
        raise SystemExit("the journal of accepted records is empty: the room was never armed")
    return globals()[f"grade_{given['family']}"](given["truth"])


def main(action, text):
    print(json.dumps({"answer": globals()[action](json.loads(text))}))
