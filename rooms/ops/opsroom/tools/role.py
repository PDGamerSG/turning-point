"""role - which node holds the role, and how it changes

role status            what the database says, and what each node says itself
role handover NODE     ask the present holder to finish its open work and hand over to NODE
role force NODE        make NODE the holder without asking the present one
"""

from __future__ import annotations

from ..common import NoAnswer, all_units, ask
from .base import call, fail, quiet_pipe, words

ALIASES = {"status": "status", "show": "status", "list": "status"}
ALIASES |= {word: "handover" for word in ("handover", "hand-over", "transfer")}
ALIASES |= {word: "force" for word in ("force", "takeover", "take-over", "seize")}


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    nodes = {unit.name: unit for unit in all_units("node")}
    if not nodes:
        fail("this machine has no service for this tool. See: svc status")
    if action == "status":
        said = {}
        for name, unit in nodes.items():
            try:
                said[name] = ask(unit, "GET", "/state")[1]
            except NoAnswer:
                said[name] = None
        recorded = next((state["recorded"] for state in said.values() if state and "recorded" in state), "?")
        print(f"the database says the holder is {recorded}")
        for name, state in said.items():
            if state is None or "holds" not in state:
                print(f"{name} does not answer")
            elif state["holds"]:
                print(f"{name} says: I hold the role, {len(state['hand'])} item(s) in hand")
            else:
                print(f"{name} says: I am on standby, I hold nothing")
        return
    targets = [word for word in rest if word in nodes]
    if len(targets) != 1:
        fail(f"name the node that shall hold the role: role {action} NODE. Nodes: {', '.join(nodes)}")
    target = targets[0]
    if action == "force":
        print(call(nodes[target], "POST", "/force")["text"])
        return
    other = next(unit for name, unit in nodes.items() if name != target)
    print(call(other, "POST", "/handover", {"to": target})["text"])


if __name__ == "__main__":
    quiet_pipe(main)
