"""Count runs of stage.sh and say whether each prediction held.

python3 judge.py FOLDER BUILD...: each file there is the output of one run, named BUILD-STAGING-NUMBER.txt.
It prints a table in Markdown. It ends with 1 when
- a run with the fence failed, also one that does not count: it tested too little, and still may lose nothing,
- a build has too few runs that count,
- the released build lost a change with every disk kept.
When the released build lost nothing where we said it would, that is only named.
"""

import re
import sys
from collections import defaultdict
from pathlib import Path

NEEDED = {"lost": 10, "again": 10, "new": 10, "kept": 10, "old": 5, "floor": 5}
NEEDED |= {"partly": 10, "upgrade": 5, "unready": 4, "late": 4, "mixed": 8, "copy": 3}
NEEDED |= {"once": 5, "snap": 5, "lease": 5}
NEEDED_RELEASED = {"lost": 10, "partly": 10, "kept": 10, "new": 10, "old": 5, "snap": 5}


def number(value):
    return int(value) if re.fullmatch(r"\d+", value or "") else None


def within(run, name, limit):
    took = number(run.get(name))
    return took is not None and took <= limit


def counts(staging, run):
    """Whether the run tested what it is for."""
    if "broken" in run:
        return False
    if staging == "partly" and not 0 < (number(run.get("part")) or 0) < (number(run.get("whole")) or 0):
        return False
    if staging == "lease":
        # The old leader has to lead again, at a term below the vote of the emptied node.
        found, raised = (number(run.get(name)) or 0 for name in ("leader_term", "emptied_term"))
        return run.get("led") == "yes" and raised > found + 1
    if staging == "snap" and (run.get("compacted") != "2" or not number(run.get("snapshot_lines"))):
        return False
    return (
        staging not in ("lost", "again", "kept", "partly", "copy", "once", "snap")
        or (number(run.get("while_held")) or 0) >= 2
    )


def held(staging, run):
    """Whether all that the fence promises for this staging held in the run."""
    if staging == "mixed":
        return within(run, "first_ms", 30000) and run.get("same") == "yes"
    if staging == "copy":
        # A limit, and the page says so: here a change has to be missing.
        return (number(run.get("lost")) or 0) > 0
    if staging in ("new", "unready"):
        return within(run, "first_ms", 30000) and within(run, "agree_ms", 30000)
    kept = number(run.get("lost")) == 0 and within(run, "agree_ms", 30000)
    if staging == "upgrade":
        enough = (number(run.get("confirmed")) or 0) >= 100
        on = within(run, "longest_gap_ms", 10000) and run.get("through") == "3"
        return kept and enough and on and run.get("unsure") == "3"
    if staging == "once":
        return kept and within(run, "after_ms", 10000) and run.get("silent") == "0"
    if staging == "lease":
        return kept and within(run, "after_ms", 10000)
    if staging == "late":
        return kept and within(run, "after_ms", 30000)
    if staging in ("lost", "again", "partly", "snap"):
        starts = {"lost": "1", "again": "3", "partly": "1", "snap": "1"}[staging]
        voted = within(run, "after_ms", 10000)
        alone = run.get("leader_before_last") == "none"
        return kept and voted and alone and run.get("silent") == "0" and run.get("fenced_starts") == starts
    if staging == "floor" and run.get("followed") != "1":
        return False
    return kept and run.get("led_by", "none") in ("none", "emptied")


def span(runs, name):
    took = [n for run in runs if (n := number(run.get(name))) is not None]
    return f"{min(took) / 1000:.1f} to {max(took) / 1000:.1f} s" if took else "-"


def main(folder, wanted):
    runs = defaultdict(list)
    for file in sorted(Path(folder).glob("*-*-*.txt")):
        build, staging, _ = file.stem.rsplit("-", 2)
        line = [line for line in file.read_text(errors="replace").splitlines() if line.startswith("RESULT ")]
        run = dict(part.split("=", 1) for part in line[-1].split()[1:]) if line else {"broken": "no-result"}
        runs[build, staging].append((file.stem, run))
    print("| Build | Staging | Runs that count | Change missing | As promised | Agree after | Votes after |")
    print("|---|---|---|---|---|---|---|")
    bad = [f"{build}: no runs" for build in wanted if build not in {build for build, _ in runs}]
    surprises, left_out = [], []
    for (build, staging), all_runs in sorted(runs.items()):
        good = [(name, run) for name, run in all_runs if counts(staging, run)]
        only = [run for _, run in good]
        missing = sum((number(run.get("lost")) or 0) > 0 for run in only)
        promised = sum(held(staging, run) for run in only)
        promise = f"{promised} of {len(only)}" if build == "fence" else "-"
        lost = f"{missing} of {len(only)}" if staging not in ("new", "unready", "mixed") else "-"
        agree, after = (
            span(only, "first_ms" if staging in ("new", "unready", "mixed") else "agree_ms"),
            span(only, "after_ms"),
        )
        count = f"{len(only)} of {len(all_runs)}"
        print(f"| {build} | `{staging}` | {count} | {lost} | {promise} | {agree} | {after} |")
        for name, run in all_runs:
            counted = (name, run) in good
            # In `copy` a change is missing when the run tested something, and none when it did not.
            excused = staging == "copy" and not counted and "broken" not in run
            if build == "fence" and not held(staging, run) and not excused:
                bad.append(f"{name}: {run}")
            elif not counted:
                left_out.append(f"{name}: {run}")
        if build == "released" and staging in ("lost", "old", "partly", "snap") and missing < len(only):
            surprises.append(f"the released build lost in {missing} of {len(only)} runs of `{staging}`")
        if build == "released" and staging == "kept" and missing:
            bad.append(f"the released build lost in {missing} of {len(only)} runs with every disk kept")
    for build, least in (("fence", NEEDED), ("released", NEEDED_RELEASED)):
        for staging, needed in least.items() if build in wanted else ():
            count = sum(counts(staging, run) for _, run in runs.get((build, staging), []))
            if count < needed:
                bad.append(f"{build} {staging}: {count} runs count, and {needed} are needed")
    for line in left_out:
        print(f"\nDoes not count: {line}")
    for line in surprises:
        print(f"\nA prediction failed: {line}.")
    for line in bad:
        print(f"\nFAILED {line}")
    return 1 if bad or not runs else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2:]))
