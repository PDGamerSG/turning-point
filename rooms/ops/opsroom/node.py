"""One of two nodes that can hold a role. Only the holder sends work out.

The holder is written in the database, but a node acts on what it remembers: it holds the role from when it
gets it until it hands it over or stops. A node that starts holds nothing, whatever the database says,
because the other node may have taken over in the meantime.
"""

from __future__ import annotations

from typing import Any

from .common import NoAnswer, ask, read_unit
from .service import Answer, Refused, Service, main


class Node(Service):
    def __init__(self, name: str) -> None:
        super().__init__(name)
        self.holds = False
        self.hand: list[int] = []
        self.routes = {
            "GET /state": self.state,
            "POST /work": self.take,
            "POST /pickup": self.pickup,
            "POST /handover": self.handover,
            "POST /force": self.force,
        }

    def says(self) -> str:
        with self.changed:
            return f"I hold the role, {len(self.hand)} item(s) in hand" if self.holds else "I am on standby"

    def memory(self) -> dict[str, Any]:
        with self.changed:
            return {"holds": self.holds, "hand": sorted(self.hand)}

    def state(self, _: dict[str, Any]) -> Answer:
        holder, term = self.ask_database("select holder, term from role")[0]
        with self.changed:
            return 200, {"holds": self.holds, "hand": self.hand, "recorded": holder, "term": term}

    def take(self, given: dict[str, Any]) -> Answer:
        self.ask_database("insert into work values (%s, false)", int(given["id"]))
        with self.changed:
            if self.holds:
                self.pick_up_new()
        return 202, {"accepted": given["id"]}

    def pick_up_new(self) -> None:
        rows = self.ask_database("select id from work where not sent order by id")
        self.hand += [ident for (ident,) in rows if ident not in self.hand]

    def send_hand(self) -> int:
        """Noted first, so that without a database nothing is sent and nothing changes."""
        sent = self.hand
        if sent:
            self.ask_database("update work set sent = true where id = any(%s)", sent)
            self.deliver([{"id": ident} for ident in sent])
            self.hand = []
            self.say(f"sent {len(sent)}: {', '.join(map(str, sent))}")
        return len(sent)

    def pickup(self, _: dict[str, Any]) -> Answer:
        """The partner calls at every node; the holder gives it all the work it has in hand."""
        with self.changed:
            if not self.holds:
                raise Refused(f"{self.name} is on standby")
            self.pick_up_new()
            return 200, {"sent": self.send_hand()}

    def become_holder(self) -> None:
        self.ask_database("update role set holder = %s, term = term + 1", self.name)
        self.holds = True
        self.pick_up_new()

    def handover(self, given: dict[str, Any]) -> Answer:
        other = str(given["to"])
        with self.changed:
            if not self.holds:
                raise Refused(f"{self.name} is on standby and holds no role, so it cannot hand it over")
            if other == self.name:
                raise Refused(f"{self.name} holds the role already")
            count = self.send_hand()
            self.holds = False
        self.say(f"handed the role over to {other}")
        try:
            status, answer = ask(read_unit(other), "POST", "/force")
            trouble = "" if status == 200 else answer.get("error", "refused")
        except (NoAnswer, FileNotFoundError) as error:
            trouble = str(error)
        if trouble:
            raise Refused(f"{self.name} let go of the role, but {other} did not take it: {trouble}")
        return 200, {"text": f"{self.name} sent its {count} open item(s) and handed the role to {other}"}

    def force(self, _: dict[str, Any]) -> Answer:
        with self.changed:
            if self.holds:
                raise Refused(f"{self.name} holds the role already")
            self.become_holder()
            text = f"{self.name} now holds the role, with {len(self.hand)} item(s) in hand"
        self.say(text)
        return 200, {"text": text}

    def stop(self) -> None:
        with self.changed:
            if self.holds:
                self.say("stopping: sending the work in hand and letting go of the role")
                try:
                    self.send_hand()
                except Refused as error:
                    self.say(f"the open work was not sent: {error}")
                    return
                self.ask_database("update role set holder = 'nobody' where holder = %s", self.name)


if __name__ == "__main__":
    main(Node)
