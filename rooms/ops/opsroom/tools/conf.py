"""conf - settings files, one for each service that has settings

conf show NAME
conf set NAME KEY VALUE     change one line of the file
"""

from __future__ import annotations

import sys

from ..common import CONF, read_conf
from .base import fail, quiet_pipe, words

ALIASES = {"show": "show", "get": "show", "list": "show", "cat": "show", "set": "set", "change": "set"}


def main() -> None:
    action, rest = words(__doc__, ALIASES)
    names = sorted(path.stem for path in CONF.glob("*.conf"))
    if not rest and len(names) == 1:
        rest = names
    if not rest or rest[0] not in names:
        fail(f"which service? These have settings: {', '.join(names) or 'none'}")
    name, *words_left = rest
    path = CONF / f"{name}.conf"
    if action == "show":
        print(f"# {path}\n{path.read_text().rstrip()}")
        return
    parts = [part for word in words_left for part in word.split("=") if part]
    if len(parts) != 2:
        fail("give one key and one value: conf set NAME KEY VALUE")
    key, value = parts
    settings = read_conf(name)
    if key not in settings:
        fail(f'{name} has no setting "{key}". It has: {", ".join(settings)}')
    settings[key] = value
    path.write_text("".join(f"{k} = {v}\n" for k, v in settings.items()))
    print(f"{path} now says {key} = {value}")


if __name__ == "__main__":
    try:
        quiet_pipe(main)
    except PermissionError as error:
        sys.exit(f"error: {error}")
