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


def test_the_forgotten_delete_is_shown_as_what_it_is():
    (one,) = [table for table in TABLES if table["name"] == "postgres-queue-live"]
    assert TABLES[0] is one
    places = one["positions"]
    assert any("delete from orders" in line for line in places[0]["shows"]["memory"])
    assert "memory" not in places[places[0]["cut"]]["shows"]
    (move,) = one["disk"]["way"]
    assert "orders: 0" in " ".join(places[places[0]["after"][move]]["shows"]["state"])


def test_every_loss_has_unfinished_work_in_memory():
    """What docs/when-is-a-disk-copy-enough.md says of all published incidents."""
    import published_numbers as numbers

    found = numbers.tables(ROOT / "results" / "tables") + numbers.tables(ROOT / "results" / "incidents")
    cases = numbers.by_rule(found)
    bad = ("loses", "partly loses", "not known")
    assert {case for case, count in cases.items() if any(count.get(one) for one in bad)} == {
        "something only in memory"
    }
    assert set(cases["neither"]) == {"right"}


def test_the_ways_for_machines_that_were_never_copied():
    from prove_never_copied import ways

    from turning_point.play import load

    found = ways(load(ROOT / "results" / "incidents" / "postgres-queue-live.json"))
    assert found["the table's way"][1] and "commit prepared" in found["the table's way"][0][-1]
    (way, solved) = found["the disk copy's way 1"]
    assert len(way) == 1 and "commit prepared" in way[0] and not solved


def test_what_leads_to_an_open_position_is_counted_as_not_known():
    """Four positions of the two `held_lock` incidents were once counted as losses."""
    import published_numbers as numbers

    found = numbers.tables(ROOT / "results" / "tables") + numbers.tables(ROOT / "results" / "incidents")
    unknown = {
        (table.name, one.id)
        for table in found
        for one in table.positions
        if not one.needs_cut and numbers.advice(table, one.id) == "not known"
    }
    assert unknown == {("held_lock-0", 15), ("held_lock-0", 28), ("held_lock-1", 2), ("held_lock-1", 10)}
    counted = numbers.by_rule(found)["something only in memory"]
    assert (counted["loses"], counted["partly loses"], counted["not known"]) == (8, 4, 4)
