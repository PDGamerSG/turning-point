"""buffer - what the forwarder holds in memory

buffer status     which records it holds and has not sent yet
buffer flush      send them now
"""

from __future__ import annotations

from .base import call, only, quiet_pipe, words

ALIASES = {"status": "status", "list": "status", "show": "status", "flush": "flush", "send": "flush"}


def main() -> None:
    action, _ = words(__doc__, ALIASES)
    unit = only("relay")
    if action == "flush":
        print(call(unit, "POST", "/flush")["text"])
        return
    state = call(unit, "GET", "/state")
    held = state["held"]
    if held:
        print(f"{unit.name} holds {len(held)} unsent records in memory: {held[0]} to {held[-1]}")
        print(f"it sends by itself when it holds {state['full']}")
    else:
        print(f"{unit.name} holds no records in memory")


if __name__ == "__main__":
    quiet_pipe(main)
