"""Try every reachable pair of a random machine and its learned table.

Run with uv run python scripts/learn_referee.py. The guests are small immutable
values. There is no I/O to wait for, so run coroutine batches in order. The
ordinary tests exercise the concurrent scheduler, failures and cancellation.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import random
from collections import Counter, deque
from collections.abc import Awaitable, Iterable
from dataclasses import dataclass, field
from itertools import combinations, product
from multiprocessing import get_context
from typing import Any
from unittest.mock import patch

from turning_point import check, learn
from turning_point.engine import Moment
from turning_point.learn import Learned, Word
from turning_point.solve import Incident


@dataclass
class Graph:
    rows: list[dict[str | None, int]]
    outputs: list[tuple[int, bool]]

    @property
    def moves(self) -> list[str]:
        return [a for a in self.rows[0] if a is not None]

    def follow(self, word: Word, start: int = 0) -> int:
        for move in word:
            start = self.rows[start][move]
        return start

    def classes(self) -> list[int]:
        # Refine all nodes, including unreachable ones. Count only reached classes later.
        groups = [0] * len(self.rows)
        while True:
            signatures = [
                (obs, *(groups[j] for j in row.values()))
                for obs, row in zip(self.outputs, self.rows, strict=True)
            ]
            updated = [signatures.index(sig) for sig in signatures]
            if groups == updated:
                return groups
            groups = updated

    def repair(self, start: int) -> list[str] | None:
        pending = deque([(start, [])])
        seen = {start}
        while pending:
            node, path = pending.popleft()
            if self.outputs[node][1]:
                return path
            for move in self.moves:
                target = self.rows[node][move]
                if target not in seen:
                    seen.add(target)
                    pending.append((target, [*path, move]))
        return None


def generate(seed: int) -> Graph:
    rng = random.Random(seed)
    n = rng.randint(2, 7)
    inputs = (*"abc"[: rng.choice([1, 2, 2, 3])], None)
    rows = [{a: rng.randrange(n) for a in inputs} for _ in range(n)]
    if rng.randrange(8) == 0:
        # One hidden path. Wrong turns and cuts go back to the start.
        for i in range(n - 1):
            correct = rng.choice(inputs[:-1])
            rows[i] = {a: i + 1 if a == correct else 0 for a in inputs}
        return Graph(rows, [(0, i == n - 1) for i in range(n)])
    lamps = rng.choice([1, 1, 2, 3])
    return Graph(rows, [(rng.randrange(lamps), rng.randrange(3) == 0) for _ in rows])


@dataclass
class Host:
    graph: Graph
    grades: dict[Word, set[int]] = field(default_factory=dict)


class Points:
    """Replace only guest operations. Each saved point holds a node and the id of its first move."""

    def __init__(
        self, host: Host, incident: Incident, rooms: int, limit: int, counts: dict[str, Any]
    ) -> None:
        self.graph, self.incident, self.counts = host.graph, incident, counts
        self.size, self.limit = 1, limit
        self.live: set[str] = set()
        self.grades = host.grades

    async def capture(
        self, word: Word, parent: Moment | None, expected: str | None = None
    ) -> tuple[str, Moment]:
        self.counts["machines"] += 1
        number = self.counts["machines"]
        node, first = 0, 0
        if parent:
            assert parent.id in self.live
            node, first = parent.handle
            assert expected == f'{{"lamp": {self.graph.outputs[node][0]}}}'
            node = self.graph.rows[node][word[-1]]
            first = first or number
            self.counts["steps"] += 1
        self.live.add(str(number))
        return f'{{"lamp": {self.graph.outputs[node][0]}}}', Moment(str(number), "", handle=(node, first))

    async def grade(self, word: Word, state: str, point: Moment) -> learn.Observation:
        self.counts["machines"] += 1
        node, first = point.handle
        assert point.id in self.live and node == self.graph.follow(word)
        self.grades.setdefault(word, set()).add(first or self.counts["machines"])
        return state, self.graph.outputs[node][1]

    async def drop(self, points: learn.Points) -> None:
        for point in points:
            self.live.remove(point.id)

    async def clean(self) -> None:
        self.live.clear()


def verdict(before: list[str] | None, after: list[str] | None, same: bool) -> str:
    if after == []:
        return "SAFE"
    if same:
        return "NO EFFECT"
    if after is None:
        return "DANGER" if before is not None else "UNKNOWN"
    assert before is not None
    return "SAFE" if len(after) < len(before) else "WIN KEPT"


def coverage(host: Host, result: Learned, extra: int) -> None:
    """Check the actual grade log independently of the suite generator and its pruning."""
    graph = host.graph
    inputs = graph.rows[0]
    inner = {
        access + middle
        for access in result.access.values()
        for depth in range(extra + 1)
        for middle in product(inputs, repeat=depth)
    }
    cover = inner | {(*word, a) for word in inner for a in inputs}
    assert cover <= host.grades.keys(), "missing path through the last layer"

    # Every recorded prefix, even from a discarded hypothesis, must fit the final one.
    rows = {(): 0}
    for word in host.grades:
        if word:
            before = result.table.positions[rows[word[:-1]]]
            move = word[-1]
            target = before.after_cut if move is None else before.after[move]
            assert target is not None
            rows[word] = target
        row = result.table.positions[rows[word]]
        assert (row.state["lamp"], row.passes) == graph.outputs[graph.follow(word)]
    assert all(rows[word] == i for i, word in result.access.items())

    # Find suffixes actually tested from every inner path. For each pair of rows,
    # one of those suffixes must also have been tried from each relevant last step.
    if len(result.access) == 1:
        return
    common = set(host.grades)
    for word in inner:
        common = {s for s in common if word + s in host.grades}
    answers = {s: [graph.outputs[graph.follow(word + s)] for word in result.access.values()] for s in common}
    distinct = {
        (i, j): [s for s, obs in answers.items() if obs[i] != obs[j]]
        for i, j in combinations(result.access, 2)
    }
    for word in cover - inner:
        at = rows[word]
        for other in result.access:
            if other != at:
                suffixes = distinct[min(at, other), max(at, other)]
                assert any(word + s in host.grades for s in suffixes), "missing distinction"


def judge(graph: Graph, result: Learned, extra: int) -> Counter[str]:
    table = result.table
    classes = graph.classes()
    repairs = [graph.repair(i) for i in range(len(graph.rows))]
    assert table.moves == graph.moves
    assert set(result.witnesses) == set(combinations(result.access, 2))
    origins = [graph.follow(result.access[i]) for i in range(len(table.positions))]
    for (a, b), suffix in result.witnesses.items():
        assert (
            graph.outputs[graph.follow(suffix, origins[a])] != graph.outputs[graph.follow(suffix, origins[b])]
        )

    pairs = {(0, 0)}
    pending = [(0, 0)]
    errors = checks = 0
    differs = False
    while pending:
        node, row = pending.pop()
        p = table.positions[row]
        differs |= graph.outputs[node] != (p.state["lamp"], p.passes)
        differs |= classes[node] != classes[origins[row]]
        differs |= p.wins_in != (None if repairs[node] is None else len(repairs[node]))
        differs |= p.proven_lost != (repairs[node] is None)
        differs |= check.shortest(table, row) != (repairs[node] or [])
        for move, got, _ in check.verdicts(table, row):
            to = graph.rows[node][move]
            wanted = verdict(repairs[node], repairs[to], classes[node] == classes[to])
            errors += got != wanted
            checks += 1
        for move, target in graph.rows[node].items():
            next_row = p.after[move] if move is not None else p.after_cut
            assert next_row is not None
            if (target, next_row) not in pairs:
                pairs.add((target, next_row))
                pending.append((target, next_row))

    inside = len({classes[node] for node, _ in pairs}) <= len(origins) + extra
    if inside:
        assert not errors and not differs
    key = "inside" if inside else "outside"
    return Counter(
        {
            key: 1,
            key + "_checks": checks,
            key + "_wrong_verdicts": errors,
            key + "_wrong_machines": int(bool(errors)),
            key + "_different_future": int(differs),
        }
    )


async def serial[T](jobs: Iterable[Awaitable[T]]) -> list[T]:
    return [await job for job in jobs]


async def trials(seeds: range) -> list[Counter[str]]:
    totals = [Counter() for _ in range(3)]
    for seed in seeds:
        graph = generate(seed)
        for extra, total in enumerate(totals):
            incident = check.incident({"name": "random", "moves": graph.moves})
            try:
                host = Host(graph)
                result = await learn.learn(host, incident, extra=extra, seed=seed)
                cert = result.certificate
                if not cert["certified"]:
                    total["refused"] += 1
                    continue
                assert len(host.grades) == cert["sequences"]
                assert all(len(first) >= 2 for first in host.grades.values())
                coverage(host, result, extra)
                total.update(judge(graph, result, extra))
                total["machines"] += cert["machines"]
                total["counterexamples"] += cert["counterexamples"]
            except Exception as error:
                raise AssertionError((seed, extra, graph)) from error
    return totals


def worker(seeds: range) -> list[Counter[str]]:
    os.nice(15)
    with patch.object(learn, "together", serial), patch.object(learn, "_Copies", Points):
        return asyncio.run(trials(seeds))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=20_000)
    parser.add_argument("--workers", type=int, default=2, choices=range(1, 5))
    args = parser.parse_args()
    batches = [range(i, args.count, args.workers) for i in range(args.workers)]
    with get_context("spawn").Pool(args.workers) as pool:
        results = pool.map_async(worker, batches).get(timeout=590)
    for extra, parts in enumerate(zip(*results, strict=True)):
        totals: Counter[str] = Counter()
        for part in parts:
            totals.update(part)
        print(f"extra={extra}", dict(totals), flush=True)


if __name__ == "__main__":
    main()
