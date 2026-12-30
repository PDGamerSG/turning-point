"""How every tool reads its words and reports trouble. Forgiving about order, dashes and habits."""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import Any, NoReturn

from ..common import NoAnswer, Unit, all_units, ask


def fail(text: str) -> NoReturn:
    print(f"error: {text}")
    sys.exit(1)


def words(help_text: str, aliases: dict[str, str]) -> tuple[str, list[str]]:
    """The action (found by any of its names, anywhere on the line) and the other words."""
    given = [word for word in sys.argv[1:] if word]
    if not given or {"-h", "--help", "help"} & set(given):
        print(help_text.strip())
        sys.exit(0)
    for word in given:
        action = aliases.get(word.lower().lstrip("-").replace("_", "-"))
        if action:
            given.remove(word)
            return action, given
    print(f'error: "{given[0]}" is not something this tool can do.\n{help_text.strip()}')
    sys.exit(2)


def number(rest: list[str], what: str) -> int:
    """The one number on the line, however it was written: 12, #12, --id=12."""
    found = [digits for word in rest if (digits := "".join(filter(str.isdigit, word)))]
    if len(found) != 1:
        fail(f"give one {what}" + (f", not {len(found)}" if found else ""))
    return int(found[0])


def only(kind: str) -> Unit:
    units = all_units(kind)
    if not units:
        fail("this machine has no service for this tool. See: svc status")
    return units[0]


def call(unit: Unit, method: str, path: str, body: Any = None) -> dict[str, Any]:
    try:
        status, answer = ask(unit, method, path, body)
    except NoAnswer as error:
        fail(f"{error}. See: svc status")
    if status >= 400:
        fail(answer.get("error", str(answer)))
    return answer


def table(rows: list[tuple[str, ...]]) -> str:
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]))]
    return "\n".join("  ".join(c.ljust(w) for c, w in zip(row, widths, strict=True)).rstrip() for row in rows)


def quiet_pipe(main: Callable[[], None]) -> None:
    """`tool | head -1` is a normal thing to type."""
    try:
        main()
        sys.stdout.flush()
    except BrokenPipeError:
        sys.stderr.close()
