"""The page about the learner in the 26 labs says what the files of the public run hold."""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "scripts"))
import learned_labs  # noqa: E402

PAGE = (ROOT / "incidents/others/LEARNED.md").read_text()
FILES = {path.stem: json.loads(path.read_text()) for path in learned_labs.FOUND.glob("*.json")}


def test_the_page_holds_the_table_of_the_files():
    assert learned_labs.table() in PAGE


def test_its_sums_are_those_of_the_files():
    rows = learned_labs.labs()
    answered = [lab for lab in rows if lab["answered"]]
    compared = [lab["told"] for lab in answered if lab["told"]]
    total = {key: sum(one[key] for one in compared) for key in compared[0]}
    assert f"It gave an answer in {len(answered)} of 26 labs. We had predicted 24." in PAGE
    assert f"{len(compared)} of them can be compared" in PAGE
    assert f"{total['verdicts_agree']} verdicts are the same and {total['verdicts_differ']} differ" in PAGE
    assert f"In {total['same_future']} more the full table" in PAGE
    assert not total["shortest_differ"] and not total["lost_differ"]
    sequences = sum(one["certificate"]["sequences"] for one in FILES.values())
    conflicts = sum(one["certificate"]["conflicts"] for one in FILES.values())
    assert (
        f"all {sequences:,} sequences of all labs, each tried twice, there were {conflicts} disagree" in PAGE
    )


def test_it_found_the_six_labs_where_a_server_restart_loses():
    lost = {"learner": set(), "full": set()}
    for name, one in FILES.items():
        full = json.loads((learned_labs.RECORDED / f"{name}.json").read_text())
        for who, positions in (("learner", one["table"]["positions"]), ("full", full["positions"])):
            (there,) = {to for move, to in positions[0]["after"].items() if move.startswith("docker restart")}
            if there is not None and positions[there].get("proven_lost"):
                lost[who].add(name)
    assert lost["learner"] == lost["full"] and len(lost["full"]) == 6


def test_only_the_labs_we_name_missed_the_prediction():
    assert {lab["name"][:2] for lab in learned_labs.labs() if not lab["as_predicted"]} == {"02", "04"}
