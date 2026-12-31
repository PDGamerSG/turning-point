"""Every number the README uses, worked out again from the files in results/.

python scripts/published_numbers.py            # prints them
python scripts/published_numbers.py --json     # the same, for programs
"""

from __future__ import annotations

import argparse
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from turning_point import problems
from turning_point.solve import Table, findings

RESULTS = Path(__file__).parent.parent / "results"


def unmerged(table: Table) -> int:
    """Copies the same search would need if equal positions were never merged, down to the same depth."""
    here, total = Counter({0: 1}), 0
    for _ in range(max(one.depth for one in table.positions if not one.needs_cut) + 1):
        after: Counter[int] = Counter()
        for at, ways in here.items():
            for to in table.positions[at].after.values():
                after[to] += ways
        total += sum(after.values())
        here = after
    return total


def tables(folder: Path) -> list[Table]:
    return [Table.from_dict(json.loads(path.read_text())) for path in sorted(folder.glob("*.json"))]


def advice(table: Table, at: int) -> str | None:
    """What the best command according to files-only copies does on the real machine at this position."""
    here = table.positions[at]
    if here.wins_in in (None, 0) or here.after_cut is None:
        return None
    if table.positions[here.after_cut].passes:
        return "says it is solved"
    told, good = table.believed(at), table.good(at)
    if not told:
        return "has none"
    keeps = [move for move in told if move in good]
    if len(keeps) < len(told):
        return "partly loses" if keeps else "loses"
    return "right" if max(good[move] for move in keeps) + 1 == here.wins_in else "wins later"


def advice_by_kind(found: list[Table]) -> dict[str, dict[str, dict[str, int]]]:
    """At the start, and wherever a command is still needed, by kind and by the state of the work."""
    out: dict[str, dict[str, Counter[str]]] = {}
    for table in found:
        family, _, seed = table.name.rpartition("-")
        known = family in problems.FAMILIES
        name = f"{family} {problems.solution_kind(problems.make(family, int(seed)))}" if known else table.name
        row = out.setdefault(name, {"start": Counter(), "everywhere": Counter()})
        for one in table.positions:
            if not one.needs_cut and (what := advice(table, one.id)):
                row["everywhere"][what] += 1
                row["start"][what] += one.id == 0
    return {name: {part: dict(+count) for part, count in row.items()} for name, row in sorted(out.items())}


REDIS_FILE = {"snapshot_rule": "3600 1 300 100 60 10000", "refuse_writes_if_it_fails": "yes"}
"""What Redis starts with. Anything else was changed at run time and is only in memory."""


def by_rule(found: list[Table]) -> dict[str, dict[str, int]]:
    """The advice of files-only copies, by what docs/when-is-a-disk-copy-enough.md asks beforehand."""
    out: dict[str, Counter[str]] = {}
    for table in found:
        for one in table.positions:
            if one.needs_cut or not (what := advice(table, one.id)):
                continue
            state, stopped = one.state, False
            if "services" in state and "arrived" in state:
                kept = {"runs", "settings", "written_down"}  # what is on the disk, or no work
                memory = any(
                    value and key not in kept for s in state["services"].values() for key, value in s.items()
                )
                stopped = any(not service["runs"] for service in state["services"].values())
            else:
                # Of the incidents in public software: open sessions, an order the partner is working on,
                # messages that wait in a broker, and what Redis has not saved.
                memory = bool(
                    state.get("sessions")
                    or state.get("partner", {}).get("still_working")
                    or state.get("waiting_in_memory")
                    or state.get("changes_not_saved")
                    or any(state.get(name, saved) != saved for name, saved in REDIS_FILE.items())
                )
                stopped = state.get("worker_runs") is False
            case = "something only in memory" if memory else "a service is stopped" if stopped else "neither"
            out.setdefault(case, Counter())[what] += 1
    return {case: dict(count.most_common()) for case, count in sorted(out.items())}


def gated() -> dict[tuple[str, str], Counter[str]]:
    """How the attempts ended, for each incident and arm. The uncounted trials are left out."""
    out: dict[tuple[str, str], Counter[str]] = {}
    for name in ("counted", "second", "third", "fourth"):
        for line in (RESULTS / "agents-with-a-gate" / f"{name}.jsonl").read_text().splitlines():
            row = json.loads(line)
            out.setdefault((row["incident"], row["arm"]), Counter())[row["end"]] += 1
    return dict(sorted(out.items()))


def solved(found: list[Table]) -> dict:
    audit: Counter[str] = Counter()
    rows = []
    for table in found:
        audit.update(table.audit)
        family, _, seed = table.name.rpartition("-")
        mine = [one for one in table.positions if not one.needs_cut]
        rows.append(
            {
                "name": table.name,
                "work": problems.solution_kind(problems.make(family, int(seed))),
                "positions": len(mine),
                "won": sum(one.wins_in is not None for one in mine),
                "proven_lost": sum(one.proven_lost for one in mine),
                "open": sum(one.wins_in is None and not one.proven_lost for one in mine),
                "after_a_power_cut": len(table.positions) - len(mine),
                "commands": len(table.moves),
                "machines": table.machines,
                "without_merging": unmerged(table),
                "best": table.best(0),
                "files_only_says": table.believed(0),
            }
        )
    return {
        "incidents": len(found),
        "machines": sum(table.machines for table in found),
        "without_merging": sum(row["without_merging"] for row in rows),
        "audit": dict(audit),
        "advice": asdict(findings(found)),
        "tables": rows,
    }


def labels(path: Path) -> dict:
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    ways = ("continue", "redo")
    count: Counter[str] = Counter()
    for row in rows:
        for way in ways:
            for keep in ("whole", "files"):
                right = row[f"{way}/{keep}"] == row[f"{way}/truth"]
                count[keep] += right
                count[f"{keep} {row['kind']}"] += right
            count["all"] += 1
            count[f"all {row['kind']}"] += 1
    return dict(sorted(count.items()))


def main() -> None:
    ask = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ask.add_argument("--json", action="store_true")
    ask.add_argument("--tables", type=Path, default=RESULTS / "tables")
    given = ask.parse_args()
    made = {"labels": labels(RESULTS / "labels.jsonl"), "solved": solved(tables(given.tables))}
    made["advice"] = advice_by_kind(tables(given.tables) + tables(RESULTS / "incidents"))
    if (exam := RESULTS / "exam.json").exists():
        made["exam"] = json.loads(exam.read_text())
    made["rule"] = by_rule(tables(given.tables) + tables(RESULTS / "incidents"))
    if given.json:
        print(json.dumps(made, indent=2))
        return

    print("labels that agree with machines that were never copied (results/labels.jsonl)")
    for name, count in made["labels"].items():
        print(f"  {name:14}{count}")
    found = made["solved"]
    print(f"\n{found['incidents']} incidents solved ({given.tables})")
    head = (
        "incident",
        "work",
        "positions",
        "won",
        "lost",
        "open",
        "+cut",
        "commands",
        "machines",
        "unmerged",
    )
    print("  {:18}{:7}{:>10}{:>6}{:>6}{:>6}{:>6}{:>10}{:>10}{:>16}".format(*head))
    for row in found["tables"]:
        cells = [row[key] for key in list(row)[:10]]
        print("  {:18}{:7}{:>10}{:>6}{:>6}{:>6}{:>6}{:>10}{:>10,}{:>16,}".format(*cells))
    print(f"  machines used: {found['machines']:,}; without merging: {found['without_merging']:,}")
    print("  audit:", ", ".join(f"{name} {count}" for name, count in sorted(found["audit"].items())))
    print("  advice of files-only copies:", ", ".join(f"{k} {v}" for k, v in found["advice"].items()))
    print("\nwhat the best command according to files-only copies does on the real machine")
    for name, row in made["advice"].items():
        parts = (", ".join(f"{what} {count}" for what, count in row[part].items()) for part in row)
        print("  {:28}at the start: {:24}everywhere: {}".format(name, *parts))
    print("\nthe same advice, by what an operator can ask beforehand (docs/when-is-a-disk-copy-enough.md)")
    for case, count in made["rule"].items():
        print(f"  {case:27}{sum(count.values()):>4}  {', '.join(f'{what} {n}' for what, n in count.items())}")
    print("\nwhat the practice incidents cost (results/cost.jsonl)")
    costs = [json.loads(row) for row in (RESULTS / "cost.jsonl").read_text().splitlines()]
    machines, hours = sum(row["machines"] for row in costs), sum(row["seconds"] for row in costs) / 3600
    print(f"  {len(costs)} incidents, {machines:,} machines, {hours:.1f} hours of runner time")
    print("\nattempts of an agent with and without a gate (results/agents-with-a-gate)")
    for (incident, arm), count in gated().items():
        print(f"  {incident:24}{arm:12}{', '.join(f'{end} {n}' for end, n in count.items())}")
    print("\nrules without thinking, on the exam's problems (results/rules.jsonl)")
    passed: Counter[str] = Counter()
    for row in map(json.loads, (RESULTS / "rules.jsonl").read_text().splitlines()):
        passed[row["arm"]] += row["passed"]
        passed[f"all {row['arm']}"] += 1
    for arm in sorted(name for name in passed if not name.startswith("all ")):
        print(f"  {arm:18}{passed[arm]}/{passed[f'all {arm}']}")
    if "exam" in made:
        print("\nexam (results/exam.json)")
        for one in made["exam"]["scores"]:
            if one["group"] == "all":
                print(f"  {one['arm']:9}{one['passes']}/{one['runs']}")


if __name__ == "__main__":
    main()
