"""What the pages say is what the committed files hold, and every link inside the repository works."""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

import pytest

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "scripts"))
import published_numbers as numbers  # noqa: E402

PAGES = [ROOT / "README.md", ROOT / "JUDGES.md", *sorted((ROOT / "docs").glob("*.md"))]
PAGES += sorted((ROOT / "results").glob("*.md")) + sorted((ROOT / "incidents").glob("*/README.md"))
EXAM, REPEAT = numbers.RESULTS / "exam", numbers.RESULTS / "exam-seed-1"
OURS, PUBLIC = (numbers.tables(numbers.RESULTS / name) for name in ("tables", "incidents"))


def facts() -> dict[str, list[tuple[str, tuple]]]:
    """Pattern by pattern: wherever a page says this, these must be the numbers."""
    positions = [one for table in OURS for one in table.positions]
    audit = Counter()
    for table in OURS:
        audit.update(table.audit)
    rule = numbers.by_rule(OURS + PUBLIC)
    total = sum(sum(count.values()) for count in rule.values())
    losing = {case: count.get("loses", 0) + count.get("partly loses", 0) for case, count in rule.items()}
    unknown = {case: count.get("not known", 0) for case, count in rule.items()}
    memory, neither = "something only in memory", "neither"
    assert set(losing.values()) == {0, losing[memory]} and set(unknown.values()) == {0, unknown[memory]}
    told = ("right", "wins later", "says it is solved", "has none")
    decided = numbers.findings(OURS)
    assert set(rule[neither]) == {"right"}
    costs = [json.loads(line) for line in (numbers.RESULTS / "cost.jsonl").read_text().splitlines()]
    rules = [json.loads(line) for line in (numbers.RESULTS / "rules.jsonl").read_text().splitlines()]
    passed = Counter(row["arm"] for row in rules if row["passed"])
    won, lost = sum(p.wins_in is not None for p in positions), sum(p.proven_lost for p in positions)
    both, right = audit["moves_compared"], rule[neither]["right"]
    commands = both - audit["cuts_compared"]
    every, labels = len(OURS + PUBLIC), numbers.labels(numbers.RESULTS / "labels.jsonl")
    agents = numbers.gated()

    def lost_by(arm: str) -> int:
        return sum(
            count["lost"]
            for (incident, one), count in agents.items()
            if one == arm and "dead" not in incident
        )

    def passes(folder: Path, arm: str) -> int:
        return sum(json.loads(line)["passed"] for line in (folder / f"{arm}.jsonl").read_text().splitlines())

    conduct = json.loads((numbers.RESULTS / "exam.json").read_text())["conduct"]
    redid = tuple(conduct[arm]["redid_live_work"] for arm in ("files", "whole"))

    return {
        "labels": (
            r"(\d+) of (\d+)\. In a copy of the disk alone it has in (\d+) of (\d+), and in (\d+) of (\d+) "
            r".*? two rival ways to act in (\d+) problems",
            (
                labels["whole"],
                labels["all"],
                labels["files"],
                labels["all"],
                labels["files live"],
                labels["all live"],
                labels["all"] / 2,
            ),
        ),
        "how many positions": (r"\b(\d{3}) positions (?:of|where a command)", (total,)),
        "how many incidents": (r"\b(\d+) published incidents", (every,)),
        "the losses": (r"In (\d+) of them the disk copy's advice loses", (losing[memory],)),
        "every loss had it": (r"All (\d+) had something that existed only in memory", (losing[memory],)),
        "the rule's table, memory": (
            r"\| something that matters only in memory " + r"\| (\d+) " * 7,
            (
                sum(rule[memory].values()),
                *(rule[memory][one] for one in told),
                losing[memory],
                unknown[memory],
            ),
        ),
        "our own incidents": (
            r"In (\d+) it lost the incident, in (\d+) part of its advice did, and in (\d+) it had none\. "
            r"In (\d+) we do not know from the tables",
            (decided.files_wrong, decided.files_split, decided.files_silent, decided.files_unknown),
        ),
        "right without memory": (r"advice was right in (\d+) of (\d+)", (right, right)),
        "the rule's table, neither": (r"\| neither \| (\d+) \| (\d+) \|", (right, right)),
        "our positions": (r"(\d{3}): (\d{3}) can be won, (\d{3}) proven lost", (len(positions), won, lost)),
        "judges, positions": (
            r"of (\d{3}) states (\d{3}) are won and (\d{3}) proven",
            (len(positions), won, lost),
        ),
        "machines": (r"\| Machines \| ([\d,]+)\.", (sum(table.machines for table in OURS),)),
        "merges": (r"(\d+) merged positions", (audit["merges_checked"],)),
        "moves": (r"([\d,]+) commands and (\d+) power cuts compared", (commands, audit["cuts_compared"])),
        "moves, hard questions": (r"0 of ([\d,]+) in the fourteen", (both,)),
        "lost positions tried": (
            r"([\d,]+) commands run from all (\d+) lost",
            (audit["moves_from_lost"], audit["lost_checked"]),
        ),
        "idle commands": (r"(\d+) given three times", (audit["repeats_checked"],)),
        "cost": (
            r"([\d,]+) machines(?: and|\*\* and| in) ([\d.]+) hours",
            (_sum(costs, "machines"), _hours(costs)),
        ),
        "rules": (
            r'"always continue the work" passes (\d+) and "always do it again" passes (\d+)',
            (passed["always-continue"], passed["always-redo"]),
        ),
        "exam": (
            r"(\d+) against (\d+)(?:\*\* passed| of 168)",
            (passes(EXAM, "whole"), passes(EXAM, "files")),
        ),
        "exam, trained again": (
            r"\b(\d{3}) against (\d{2})\b(?! of)",
            (passes(REPEAT, "whole"), passes(REPEAT, "files")),
        ),
        "exam, live work done again": (
            r"still running in (\d+) of 60 problems, against (\d+)",
            redid,
        ),
        "agents, silent gates": (
            r"(\d+) of 40 (?:attempts, behind the same gate with whole copies|lost behind the disk gate,)"
            r" (\d+) of 40",
            (lost_by("files-quiet"), lost_by("whole-quiet")),
        ),
        "agents, first test": (
            r"(\d+) of 40 lost with disk copies \(.*?\), (\d+) of 40 with whole",
            (lost_by("files"), lost_by("whole")),
        ),
        "the refusal": (r"Played afterwards: (\d+) of (\d+)", (passed["redo-if-refused"], 168)),
    }


def _sum(rows: list[dict], key: str) -> int:
    return sum(row[key] for row in rows)


def _hours(rows: list[dict]) -> float:
    return round(_sum(rows, "seconds") / 3600, 1)


@pytest.mark.parametrize("what", facts())
def test_a_number_on_a_page_is_the_number_in_the_files(what: str):
    pattern, wanted = facts()[what]
    found = [
        (page.relative_to(ROOT), tuple(float(one.replace(",", "")) for one in match.groups()))
        for page in PAGES
        for match in re.finditer(pattern, page.read_text())
    ]
    assert found, "no page says this any more: change or remove the pattern"
    assert not [one for one in found if one[1] != tuple(map(float, wanted))], f"the files say {wanted}"


def test_every_link_inside_the_repository_leads_somewhere():
    broken = []
    for page in PAGES:
        for link in re.findall(r"\]\((?!https?:)([^)\s]+)\)", page.read_text()):
            path, _, anchor = link.partition("#")
            target = (page.parent / path).resolve() if path else page
            if not target.exists():
                broken.append(f"{page.name}: {link}")
            elif anchor and target.suffix == ".md" and anchor not in _anchors(target):
                broken.append(f"{page.name}: no heading {anchor}")
    assert not broken


def _anchors(page: Path) -> set[str]:
    """As GitHub makes them from the headings."""
    heads = re.findall(r"^#+ (.+)$", page.read_text(), re.M)
    return {re.sub(r"[^\w\- ]", "", head.lower()).replace(" ", "-") for head in heads}


def test_the_readme_stays_short_and_shows_every_incident_in_public_software():
    text = (ROOT / "README.md").read_text()
    assert len(text.split()) < 1550
    folders = {path.parent.name for path in (ROOT / "incidents").glob("*/*.toml")} - {"postgres"}
    assert not [one for one in folders if f"incidents/{one}/README.md" not in text]


def test_the_picture_of_the_exam_is_the_one_the_answers_give():
    import exam_chart

    for mode in exam_chart.MODES:
        assert (ROOT / f"docs/exam-{mode}.svg").read_text() == exam_chart.draw(mode)
    assert exam_chart.counts()[True] == {"whole": (95, 96), "files": (48, 96), "base": (19, 96)}


def test_no_rehearsal_of_the_published_trials_was_unclear():
    """So holding back what is unclear, as the gate does since, would have changed none of them."""
    said = [
        verdict
        for path in (numbers.RESULTS / "agents-with-a-gate").glob("*.jsonl")
        for line in path.read_text().splitlines()
        for _, verdict in json.loads(line).get("asked", [])
        if verdict
    ]
    assert "UNKNOWN" not in said
    assert f"in all {len(said):,} rehearsals" in (ROOT / "docs/agents-with-a-gate.md").read_text()


def test_the_map_the_judges_open_is_the_incident_the_page_talks_about():
    page = (ROOT / "JUDGES.md").read_text()
    (path,) = re.findall(r"turning_point\.play --table (\S+)", page)
    assert json.loads((ROOT / path).read_text())["name"] == "postgres-queue-live"


@pytest.mark.parametrize(
    ("page", "anchor"),
    [
        ("running-it.md", "What it does to your machine"),
        ("how-it-uses-virtax.md", "A copy of the network"),
        ("your-own-incident.md", "| `machines`"),
        ("limits.md", "a running group"),
    ],
)
def test_live_capture_limits_are_beside_the_instructions(page, anchor):
    text = (ROOT / "docs" / page).read_text()
    line = next(line for line in text.splitlines() if anchor in line)
    assert "any image" not in line and "never pauses" not in line
    for term in ("OCI", "`sh`", "`timeout`", "pause", "original", "`--compare`", "`state`"):
        assert term in line, term


def test_the_template_names_the_image_requirements():
    text = (ROOT / "docs/template/Dockerfile").read_text()
    assert all(word in text for word in ("OCI", "`sh`", "`timeout`"))


def test_the_pages_give_the_numbers_of_the_learned_tables():
    page = (ROOT / "docs/learned-states.md").read_text()
    readme = (ROOT / "README.md").read_text()
    for path in sorted((numbers.RESULTS / "learned").glob("*.json")):
        proof = json.loads(path.read_text())["certificate"]
        assert proof["certified"] and not proof["conflicts"] and not proof["failed"]
        if path.stem.startswith("failover"):  # its recording stops at the loss, so only the start is compared
            assert proof["states"] == 4 and f"{proof['machines']:,} machines" in page
            continue
        told = proof["comparison"]
        assert not told["verdicts_differ"] and not told["shortest_differ"]
        agree = told["verdicts_agree"]
        row = rf"\| {proof['states']} \| {agree} of {agree} \| [^|]+ \| {proof['machines']:,} "
        row += rf"\| {proof['seconds'] / 60:.0f} \|"
        assert re.search(row, page), path.name
        if f"learned/{path.name}" in readme:
            assert f"[{agree} of {agree} verdicts](results/learned/{path.name})" in readme


def test_the_front_pages_give_the_outcome_of_the_blind_trials():
    said = {}
    for folder in ("live", "one-writer"):
        trials = [
            json.loads(path.read_text()) for path in (numbers.RESULTS / "learned" / folder).glob("*.json")
        ]
        for one in (trial for trial in trials if trial.get("passed")):
            draw = one["plan"]["draw"] if "plan" in one else one["draw"]
            assert sorted(draw.values()) == ["kept", "restarted"]
            for group, kind in draw.items():
                (verdict,) = {v for move, v in one["answers"][group]["verdicts"].items() if "promote" in move}
                fresh = one["fresh"][kind]
                found = fresh.get("promote_then_stop", fresh)["trial"]["found"]
                count = said.setdefault(folder, Counter())
                count[kind, verdict, len(found)] += 1
    right = {("kept", "DANGER", 0): 4, ("restarted", "SAFE", 3): 4}
    assert said == {"live": right, "one-writer": {outcome: 8 for outcome in right}}
    readme = (ROOT / "README.md").read_text()
    assert "| **DANGER**, 8 of 8 | fails with 0 of 3 orders, 8 of 8 |" in readme
    assert "| **SAFE**, 8 of 8 | works with 3 of 3 orders, 8 of 8 |" in readme
    assert "right in [4 of 4 trials]" in readme
    site = (ROOT / "site/index.html").read_text()
    assert "<strong>Danger</strong>, in 8 of 8 trials" in site
    assert "<strong>Safe</strong>, in 8 of 8 trials" in site
