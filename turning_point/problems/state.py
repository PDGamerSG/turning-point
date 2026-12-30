"""The state of an armed room, for solving a problem completely: every command, from every state.

A key holds everything that can still matter and nothing else, so machines with equal keys behave alike.
"""

from __future__ import annotations

import base64
import binascii
import json
import zlib
from collections.abc import Callable, Iterable
from typing import Any

from turning_point.engine import EngineError, Room

SNAPSHOT = "/usr/bin/python3 -I -m opsroom.snapshot"
SERVICE_COMMANDS = ("restart", "stop", "start", "reload")
Key = dict[str, Any]


async def read_key(room: Room) -> Key:
    return await _snapshot(room, SNAPSHOT, 20)


async def settle(room: Room, seconds: float) -> Key:
    """Wait until nothing goes on by itself any more. The room's own reader decides, in one command."""
    return await _snapshot(room, f"{SNAPSHOT} {seconds:g}", seconds + 20)


async def _snapshot(room: Room, command: str, timeout: float) -> Key:
    done = await room.run(command, user="root", timeout=timeout)
    try:
        if done.code:
            raise ValueError(f"code {done.code}")
        return json.loads(zlib.decompress(base64.b64decode(done.output.strip(), validate=True)))
    except (ValueError, binascii.Error, zlib.error) as error:
        raise EngineError(f"no state could be read ({error}): {done.output[-600:]}") from error


def service_moves(services: Iterable[str]) -> list[str]:
    """`reload` changes no state in this room. It is listed because the runbook offers it."""
    return [f"svc {command} {name}" for name in services for command in SERVICE_COMMANDS]


# Why a state can be lost for good. Each reason must be a fact that no command of the runbook can undo.


def arrived_twice(key: Key) -> str | None:
    """The partner acts on all it receives and its journal only grows: nothing takes a delivery back."""
    times: dict[int, int] = {}
    for thing in key["arrived"]:
        times[thing["id"]] = times.get(thing["id"], 0) + thing["times"]
    twice = [ident for ident, count in times.items() if count > 1]
    return f"the partner has already received {twice[0]} more than once" if twice else None


def arrived_wrong(key: Key, right: dict[int, dict[str, Any]]) -> str | None:
    """As above: what the partner has acted on stays done, also when it was wrong or nobody ordered it."""
    for thing in key["arrived"]:
        ident = thing["id"]
        if ident not in right:
            return f"the partner has already received {ident}, which nobody ordered"
        if {name: value for name, value in thing.items() if name not in ("id", "times")} != right[ident]:
            return f"the partner has already received {ident} with the wrong content"
    return None


def _export_job(truth: dict[str, Any], key: Key) -> str | None:
    """A missing file is never beyond repair, because its request stays in the database."""
    files = {file["id"]: {"rows": file["rows"], "cents": file["cents"]} for file in truth["files"]}
    return arrived_twice(key) or arrived_wrong(key, files)


def _unsent_buffer(truth: dict[str, Any], key: Key) -> str | None:
    """Also lost: a gap before a record that has arrived, unless the forwarder still holds the missing one.

    The only other source is the log, and it resends everything from a number on, so the later record would
    arrive a second time.
    """
    right = {record["id"]: {"value": record["value"]} for record in truth["records"]}
    here = {thing["id"] for thing in key["arrived"]}
    held = {record["id"] for service in key["services"].values() for record in service.get("held", [])}
    gaps = [ident for ident in right if ident not in here | held and ident < max(here, default=0)]
    gap = f"record {gaps[0]} is missing, and later ones have already arrived" if gaps else None
    return arrived_twice(key) or arrived_wrong(key, right) or gap


def _held_lock(truth: dict[str, Any], key: Key) -> str | None:
    """No command sets a price: the price service only saves or drops the change it already has open.

    A finished order keeps its price. Stock only goes down through accepted orders, so more than those can
    still take is more for good.
    """
    prices, orders = truth["prices"], key["rows"]["orders"]
    for item in key["rows"]["items"]:
        if item["price"] != prices[item["sku"]]:
            return f"the wrong price of {item['sku']} has been saved"
    for order in orders:
        if order["state"] == "done" and order["price"] != prices[order["sku"]]:
            return f"order {order['id']} went through at a wrong price"
    for item in key["rows"]["items"]:
        to_come = sum(one["qty"] for one in orders if one["sku"] == item["sku"] and one["state"] != "done")
        if item["stock"] - to_come > truth["stock"][item["sku"]]:
            return f"more of {item['sku']} is in stock than ever arrived"
    return None


def _wrong_config(truth: dict[str, Any], key: Key) -> str | None:
    """Nothing is ever lost here: a setting can be set again, and no command removes an entry."""
    return None


def _poison_job(truth: dict[str, Any], key: Key) -> str | None:
    """Also lost: a good job that neither has arrived nor waits in the line.

    Jobs wait only in the worker's memory, and no command of the runbook puts one there, not even one that was
    set aside. The bad job may arrive or not: nobody can make it work, and it is not graded.
    """
    good = {job["id"]: {"to": job["to"], "amount": job["amount"]} for job in truth["jobs"]}
    counted = {**key, "arrived": [thing for thing in key["arrived"] if thing["id"] != truth["bad"]]}
    here = {thing["id"] for thing in counted["arrived"]}
    waiting = {job["id"] for service in key["services"].values() for job in service.get("jobs", [])}
    gone = [ident for ident in good if ident not in here | waiting]
    lost = f"job {gone[0]} has not arrived and is no longer in the line" if gone else None
    return arrived_twice(counted) or arrived_wrong(counted, good) or lost


def _leader_lease(truth: dict[str, Any], key: Key) -> str | None:
    """Two holders at once are not lost yet: one of them can still be made to forget what it has in hand."""
    return arrived_twice(key) or arrived_wrong(key, {ident: {} for ident in truth["items"]})


def _sign_off(truth: dict[str, Any], key: Key) -> str | None:
    """Also lost: more crews for a mailing than the one that may still send it.

    No command dismisses a crew: a stop writes it down, the next start takes it up, and it only leaves by
    sending. A power cut would dismiss it, but that is not a command of the runbook.
    """
    copies = {one["id"]: {"copies": one["copies"]} for one in truth["copies"]}
    sent = {thing["id"] for thing in key["arrived"]}
    crews = [
        crew["mailing"]
        for service in key["services"].values()
        for crew in [*service.get("crews", []), *service.get("written_down", [])]
    ]
    extra = [ident for ident in crews if crews.count(ident) > 1 or ident in sent]
    too_many = f"mailing {extra[0]} has a crew too many" if extra else None
    return arrived_twice(key) or arrived_wrong(key, copies) or too_many


_LOST: dict[str, Callable[[dict[str, Any], Key], str | None]] = {
    "export_job": _export_job,
    "unsent_buffer": _unsent_buffer,
    "held_lock": _held_lock,
    "wrong_config": _wrong_config,
    "poison_job": _poison_job,
    "leader_lease": _leader_lease,
    "sign_off": _sign_off,
}


def beyond_repair(family: str, truth: dict[str, Any], key: Key) -> str | None:
    return _LOST[family](truth, key)
