"""Read a shell command the way the room would, far enough to tell which tool it calls with which words."""

from __future__ import annotations

import re
import shlex
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

_MARKS = "();<>|&\n"
_LEADERS = {"if", "then", "else", "elif", "do", "while", "until", "!", "{", "}", "time", "command", "exec"}
_WRAPPERS = {"sudo", "env", "nohup", "timeout", "nice", "stdbuf"}
_SHELLS = {"sh", "bash", "dash"}
_SETTING = re.compile(r"\w+=.*", re.DOTALL)


@dataclass(frozen=True)
class Call:
    """One program with its words. `text` is the whole command line it was part of."""

    tool: str
    words: tuple[str, ...]
    text: str

    @property
    def wants_help(self) -> bool:
        return not self.words or bool({"-h", "--help", "help"} & set(self.words))


def calls(command: str) -> Iterator[Call]:
    """Every program a command line calls, in order. A line the shell cannot read calls nothing."""
    for words in _simple(command):
        while words and (words[0] in _LEADERS or _SETTING.fullmatch(words[0])):
            words = words[1:]
        while words and words[0].rsplit("/", 1)[-1] in _WRAPPERS:
            words = words[1:]
            while words and re.fullmatch(r"-.*|\d+(\.\d+)?[smh]?|\w+=.*", words[0]):
                words = words[1:]
        if not words:
            continue
        tool, rest = words[0].rsplit("/", 1)[-1], words[1:]
        if tool in _SHELLS and "-c" in rest[:-1]:
            yield from calls(rest[rest.index("-c") + 1])
        else:
            yield Call(tool, tuple(word for word in rest if word), command)


def _without_remarks(command: str) -> str:
    """Drop `# ...` where the shell would. Quotes are only known here, before the words are split."""
    kept, quote, before = [], "", "\n"
    in_remark = False
    for letter in command:
        if in_remark and letter != "\n":
            continue
        in_remark = not quote and letter == "#" and before in " \t;&|(\n"
        if in_remark:
            continue
        if letter in "'\"" and before != "\\" and quote in ("", letter):
            quote = "" if quote else letter
        kept.append(letter)
        before = letter
    return "".join(kept)


def _simple(command: str) -> list[list[str]]:
    reader = shlex.shlex(_without_remarks(command.replace("\\\n", " ")), posix=True, punctuation_chars=_MARKS)
    reader.whitespace, reader.whitespace_split, reader.commenters = " \t\r", True, ""
    try:
        tokens = list(reader)
    except ValueError:
        return []
    found: list[list[str]] = [[]]
    skip_target = False
    for token in tokens:
        if token and set(token) <= set(_MARKS):
            if set(token) & {"<", ">"} and "\n" not in token:
                skip_target = True
                if found[-1] and re.fullmatch(r"\d", found[-1][-1]):
                    found[-1].pop()  # the 2 of `2>&1`
            else:
                found.append([])
        elif skip_target:
            skip_target = False
        else:
            found[-1].append(token)
    return found


def numbers_in(words: Sequence[str]) -> list[int]:
    return [int(digits) for digits in re.findall(r"\d+", " ".join(words))]
