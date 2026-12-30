import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
sys.path.append(str(ROOT / "scripts"))
import view  # noqa: E402

TABLES = view.tables()


def test_the_page_shows_the_committed_tables():
    assert view.PAGE.read_text() == view.page(), "run: uv run python scripts/view.py"


def test_the_two_ways_it_offers_end_where_it_says():
    for table in TABLES:
        places = table["positions"]
        at = 0
        for move in table["live"]:
            at = places[at]["after"][move]
        assert places[at]["passes"] or places[0]["wins"] is None, table["name"]
        at = places[0]["cut"]
        for move in table["disk"]["way"]:
            at = places[at]["after"][move]
        assert places[at]["passes"] or not table["disk"]["way"], table["name"]


def test_the_first_incident_loses_by_the_advice_of_the_disk_copy():
    (one,) = [table for table in TABLES if table["name"] == "export_job-1"]
    (move,) = one["disk"]["way"]
    assert one["moves"][move]["run"] == "batches resubmit 8050"
    assert "8050" in one["positions"][one["positions"][0]["after"][move]]["lost"]
    assert "memory" in one["positions"][0]["shows"]
    assert "memory" not in one["positions"][one["positions"][0]["cut"]]["shows"]
