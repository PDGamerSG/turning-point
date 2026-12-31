"""The website says what the committed files hold, and its links into the repository work."""

import json
import re

from test_pages import EXAM, OURS, PUBLIC, REPEAT, ROOT, facts, numbers

PAGE = (ROOT / "site/index.html").read_text()
TEXT = " ".join(re.sub(r"<[^>]+>", "", PAGE).split()).replace("\u2019", "'")
REPOSITORY = "https://github.com/PDGamerSG/turning-point"


def passes(folder, arm: str) -> int:
    return sum(json.loads(line)["passed"] for line in (folder / f"{arm}.jsonl").read_text().splitlines())


def test_the_numbers_in_its_text_are_those_in_the_files():
    known = {name: wanted for name, (_, wanted) in facts().items()}
    right, _ = known["right without memory"]
    said = [
        f"In {len(OURS + PUBLIC)} published incidents, the disk copy's advice lost",
        f"advice lost {known['the losses'][0]} times, in whole or in part",
        f"In {known['what is not known'][0]} more we do not know",
        f"All {known['the losses and what is not known'][0]} had something that existed only in memory",
        f"its advice was right in {right} of {right}",
        f"passed {passes(EXAM, 'whole')}, the other {passes(EXAM, 'files')}",
        f"{passes(REPEAT, 'whole')} against {passes(REPEAT, 'files')}",
        f"only reacts to a refusal passes {known['the refusal'][0]} of 168",
        f"it repeated {known['moves, in short'][0]:,} of its steps",
    ]
    assert not [one for one in said if one not in TEXT]


def test_the_opening_scene_has_as_many_slabs_as_the_incident_has_orders():
    (table,) = [one for one in PUBLIC if one.name == "postgres-queue-live"]
    state = table.positions[0].state
    scene = (ROOT / "site/src/scene.ts").read_text()
    assert f"const ORDERS = {state['orders']};" in scene
    assert f"40 of {state['orders']} orders" in TEXT
    solved = [one.state["paid"] for one in table.positions if one.wins_in == 0]
    assert solved == [40] and "const IN_BATCH = 40;" in scene


def test_its_links_into_the_repository_lead_somewhere():
    links = re.findall(rf'href="{REPOSITORY}/blob/main/([^"#]+)', PAGE)
    assert len(links) > 5
    assert not [link for link in links if not (ROOT / link).exists()]


def test_what_a_power_cut_would_lose_is_marked_by_the_published_rule():
    source = (ROOT / "site/src/map.ts").read_text()
    assert numbers.REDIS_FILE["snapshot_rule"] in source
    assert "still_working" in source
