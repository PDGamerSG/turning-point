import json
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

pytest.importorskip("virtax")

from scripts.prove_clock import Sample, errors, outcome
from turning_point.engine import Result


def test_the_probe_rejects_the_wrong_clock_in_either_direction():
    point = Sample(1000, 1000, 20, 0, 0, 20, 1, 3, 1)
    kept = Sample(1062, 1002, 22, 0, 0, 22, 1, 3, 1)
    stock = replace(kept, wall=1062, jump=60, largest=60)
    for keep, correct, wrong in ((True, kept, stock), (False, stock, kept)):
        assert not errors(correct, point, keep, 2, False)
        assert errors(wrong, point, keep, 2, False)
    # A jump that was undone, or two clocks counting a pause together.
    assert errors(replace(kept, largest=60), point, True, 2, False)
    assert errors(replace(kept, wall=1062, mono=82, uptime=82), point, True, 2, False)
    assert errors(replace(kept, uptime=82), point, True, 2, False)
    assert errors(replace(kept, running=0), point, True, 2, False)


@pytest.mark.parametrize("keep", [False, True])
async def test_the_backup_needs_both_the_expected_log_and_the_files(keep):
    log = "snapshot abc saved" if keep else "Fatal: failed to refresh lock in time"
    state = {
        "days": "14 15 16 17" if keep else "14 15 16",
        "fourth_day": "in a good snapshot" if keep else "not in the repository",
        "its_folder": "gone" if keep else "there",
        "locks": 0,
        "backup": "not running",
        "check": "good",
    }

    async def check(message, files):
        run = AsyncMock(side_effect=[Result(0, ""), Result(0, message), Result(0, json.dumps(files))])
        return await outcome(SimpleNamespace(run=run, id="copy"), keep)

    assert not await check(log, state)
    assert await check("Fatal: network error", state)
    assert await check(log, state | {"fourth_day": "in a snapshot that cannot be restored"})
