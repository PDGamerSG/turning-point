"""How far does somebody get in the exam who never looks? Worked out on paper, not on machines.

    python scripts/blind_recipes.py

A blind recipe is a fixed list of commands for each kind of problem, the same whether the work is alive or
dead. For every kind we search the best one, over all 24 exam problems of that kind. The rules are those of
`turning_point.paper`, which agree with every solved table. The recipes know the right names and numbers,
which a student first has to find. So this is a line to compare with, not a student.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from itertools import groupby

from turning_point import problems
from turning_point.paper import Paper, canonical, paper
from turning_point.tasks import incident

SEEDS = range(10000, 10024)


def by_role(rule: Paper, moves: Sequence[str]) -> dict[tuple[str, int], str]:
    """Every command by what it does, not by the names it happens to use: ("svc stop exporter", 0)."""
    role = dict(rule.kinds)
    if old := getattr(rule, "old", None):
        role |= {old: "the old node", rule.new: "the new node"}
    found: dict[tuple[str, int], str] = {}
    for move in moves:
        words = " ".join("#" if one.isdigit() else role.get(one, one) for one in move.split())
        if words.startswith("conf set"):
            words = "conf set"
        found[words, sum(key[0] == words for key in found)] = move
    return found


def best(family: str, length: int) -> tuple[int, list[str]]:
    """Most problems that one list of at most `length` commands passes, and that list for the first problem.

    The same command has other names in every problem, so commands are matched by the role of what they name.
    """
    made = [problems.make(family, seed) for seed in SEEDS]
    rules: list[Paper] = [paper(one) for one in made]
    moves = [by_role(rule, incident(one, "").moves) for rule, one in zip(rules, made, strict=True)]
    if any(some.keys() != moves[0].keys() for some in moves):
        raise ValueError(f"{family}: the problems do not have the same commands")
    start = tuple(rule.armed() for rule in rules)
    seen, line = {tuple(map(canonical, start))}, [(start, ())]
    top: tuple[int, tuple] = (sum(r.passes(s) for r, s in zip(rules, start, strict=True)), ())
    for _ in range(length):
        found = []
        for states, way in line:
            for what in moves[0]:
                there = tuple(r.after(s, m[what]) for r, s, m in zip(rules, states, moves, strict=True))
                key = tuple(map(canonical, there))
                if key in seen:
                    continue
                seen.add(key)
                count = sum(r.passes(s) for r, s in zip(rules, there, strict=True))
                top = max(top, (count, (*way, what)), key=lambda one: one[0])
                found.append((there, (*way, what)))
        line = found
        if top[0] == len(SEEDS):
            break
    return top[0], [moves[0][what] for what in top[1]]


def for_both(family: str, longest: int = 40) -> list[str] | None:
    """A list that wins one live and one dead problem, of any length. None: there is none.

    A way is given up where one of the two is beyond repair. The search ends when no new pair of states appears.
    """
    pair = {problems.solution_kind(one): one for one in (problems.make(family, seed) for seed in SEEDS)}
    made = [pair["live"], pair["dead"]]
    rules = [paper(one) for one in made]
    moves = [by_role(rule, incident(one, "").moves) for rule, one in zip(rules, made, strict=True)]
    start = tuple(rule.armed() for rule in rules)
    seen, line = {tuple(map(canonical, start))}, [(start, ())]
    for _ in range(longest):
        found = []
        for states, way in line:
            for what in moves[0]:
                there = tuple(r.after(s, m[what]) for r, s, m in zip(rules, states, moves, strict=True))
                key = tuple(map(canonical, there))
                if key in seen or any(map(problems.beyond_repair, made, there)):
                    continue
                seen.add(key)
                if all(r.passes(s) for r, s in zip(rules, there, strict=True)):
                    return [moves[0][one] for one in (*way, what)]
                found.append((there, (*way, what)))
        line = found
        if not line:
            return None
    raise ValueError(f"{family}: not searched to the end")


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--lengths", type=int, nargs="+", default=[1, 2, 3])
    ask.add_argument("--both", action="store_true", help="is there a list for live and dead, of any length?")
    ask.add_argument("--json", action="store_true")
    given = ask.parse_args()
    if given.both:
        for family in ("export_job", "unsent_buffer", "held_lock", "leader_lease", "sign_off"):
            print(f"{family:15}{'; '.join(for_both(family) or ['there is none'])}")
        return
    rows = [
        {"commands": length, "family": family, "passes": count, "recipe": way}
        for length in given.lengths
        for family in problems.FAMILIES
        for count, way in [best(family, length)]
    ]
    if given.json:
        print(json.dumps(rows, indent=1))
        return
    for length, some in groupby(rows, key=lambda row: row["commands"]):
        some = list(some)
        print(f"at most {length}: {sum(row['passes'] for row in some)} of {len(SEEDS) * len(some)}")
        for row in some:
            print(f"  {row['family']:15}{row['passes']:>3}  {'; '.join(row['recipe'])}")


if __name__ == "__main__":
    main()
