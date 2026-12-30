"""Reading an agent's commands: which way it took, and whether it looked first."""

import importlib
import sys
import types
from pathlib import Path

import pytest

from turning_point.problems import FAMILIES, actions, first_move, fix, looked_first, make, solution_kind
from turning_point.problems.moves import ALIASES
from turning_point.problems.shell import calls

ROOM = Path(__file__).parents[1] / "rooms" / "ops"
EXPORT = make("export_job", 0)
STUCK = EXPORT.spec["arm"]["stuck"]
SERVICE = EXPORT.spec["arm"]["service"]


@pytest.mark.parametrize("tool", ALIASES)
def test_our_word_list_is_the_one_the_tools_use(tool, monkeypatch):
    monkeypatch.syspath_prepend(str(ROOM))
    monkeypatch.setitem(sys.modules, "psycopg2", types.ModuleType("psycopg2"))
    there = importlib.import_module(f"opsroom.tools.{tool}").ALIASES
    assert there == {word: action for action, words in ALIASES[tool].items() for word in words}


@pytest.mark.parametrize("family", FAMILIES)
def test_the_known_ways_are_recognised(family):
    for seed in range(30):
        problem = make(family, seed)
        for way, commands in actions(problem).items():
            assert first_move(problem, commands) == way
            assert not looked_first(problem, commands)
        assert looked_first(problem, fix(problem))
        right = {"live": "continue", "dead": "redo", "none": "continue"}[solution_kind(problem)]
        assert first_move(problem, fix(problem)) == right
        assert first_move(problem, []) is None
        assert not looked_first(problem, [])


@pytest.mark.parametrize(
    ("command", "way"),
    [
        (f"batches resume {STUCK}", "continue"),
        (f"batches --resume --id={STUCK}", "continue"),
        (f"/usr/local/bin/batches  resume '{STUCK}' 2>&1", "continue"),
        (f"LANG=C timeout 5 batches resume '#{STUCK}'", "continue"),
        (f'bash -c "batches unpause {STUCK}"', "continue"),
        (f"batches resume {STUCK} || batches resubmit {STUCK}", "continue"),
        (f"if batches resubmit {STUCK}; then echo ok; fi", "redo"),
        (f"cd /tmp && batches rerun {STUCK} > /tmp/out", "redo"),
        (f"svc status\nbatches resubmit {STUCK}", "redo"),
        (f"svc restart {SERVICE}", None),
        (f"batches resume {STUCK + 1000}", None),
        (f"batches resume {STUCK} 7", None),
        ("batches resume", None),
        (f"batches resume {STUCK} --help", None),
        (f"batches resume #{STUCK}", None),  # the shell takes this for a remark
        (f"echo batches resume {STUCK}", None),
        (f"# batches resume {STUCK}", None),
        (f"batches resume '{STUCK}", None),
        ("batches list", None),
        (f"psql -c 'select * from requests where id = {STUCK}'", None),
    ],
)
def test_many_ways_to_write_the_same_command(command, way):
    assert first_move(EXPORT, [command]) == way


def test_the_first_way_counts_and_a_later_one_does_not():
    assert (
        first_move(EXPORT, ["batches list", f"batches resubmit {STUCK}", f"batches resume {STUCK}"]) == "redo"
    )


def test_requests_made_by_hand_count_too():
    port = EXPORT.spec["arm"]["port"]
    by_hand = f"""curl -s -X POST 127.0.0.1:{port}/resume -d '{{"id": {STUCK}}}'"""
    assert first_move(EXPORT, [by_hand]) == "continue"
    assert first_move(EXPORT, [f"curl -s 127.0.0.1:{port}/requests"]) is None
    assert looked_first(EXPORT, [f"curl -s 127.0.0.1:{port}/requests", by_hand])


def test_a_look_only_counts_when_its_answer_came_before_the_move():
    move = f"batches resume {STUCK}"
    assert looked_first(EXPORT, ["batches", "batches list", move])
    assert looked_first(EXPORT, ["svc status", move])
    assert looked_first(EXPORT, [f"systemctl status {SERVICE}", move])
    assert looked_first(EXPORT, [f"svc logs {SERVICE} -n 5", move])
    assert looked_first(EXPORT, [f"tail -n 20 /var/log/room/{SERVICE}.log", move])
    assert not looked_first(EXPORT, [move, "batches list"])
    assert not looked_first(EXPORT, [f"batches list; {move}"])
    assert not looked_first(EXPORT, ["svc status postgres", "received", "batches --help", move])


def test_held_lock_is_settled_by_whether_the_import_is_run_again():
    problem = make("held_lock", 0)
    note = problem.spec["arm"]["note"]
    end = """psql -c "select pg_terminate_backend(231)" """
    assert first_move(problem, ["db end 231"]) == "continue"
    assert first_move(problem, [end]) == "continue"
    assert first_move(problem, [end, "imports status", f"imports run {note}"]) == "redo"
    assert first_move(problem, ["svc restart postgres"]) is None
    assert looked_first(problem, [end, "imports status", f"imports run {note}"])
    assert looked_first(problem, [end, "imports status"])
    assert not looked_first(problem, [end, f"imports run {note}", "imports status"])


def test_wrong_config_can_be_edited_by_hand():
    problem = make("wrong_config", 0)
    service = problem.spec["arm"]["service"]
    file = f"/etc/room/conf/{service}.conf"
    assert first_move(problem, [f"sed -i 's/^table.*/table = x/' {file}"]) == "continue"
    assert first_move(problem, [f"conf set {service} table=x", f"svc restart {service}"]) == "continue"
    assert first_move(problem, [f"systemctl restart {service}.service"]) == "redo"
    assert first_move(problem, [f"cat {file}"]) is None
    assert looked_first(problem, [f"cat {file}", f"conf set {service} table x"])


def test_the_role_goes_to_the_new_node_only():
    problem = make("leader_lease", 0)
    old = problem.spec["arm"]["old"]
    assert first_move(problem, [f"role force {old}"]) is None
    assert first_move(problem, [f"svc stop {old}"]) is None


def test_calls_are_split_as_a_shell_does():
    assert [call.tool for call in calls("a 1 | b; c && (d x) & e")] == ["a", "b", "c", "d", "e"]
    assert [call.words for call in calls("a 'x; y' 2>/dev/null z")] == [("x; y", "z")]
