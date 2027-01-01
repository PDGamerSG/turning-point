import itertools
import os
import re
import subprocess
from pathlib import Path

import pytest

GITHUB = Path(__file__).parent.parent / ".github"
FROM_OUTSIDE = re.compile(r"\$\{\{[^}]*(inputs\.|matrix\.file|github\.event\.|github\.head_ref)")
A_SETTING = re.compile(r"\s*(- )?(?!run:)[\w-]+:\s")


def test_nothing_from_outside_is_pasted_into_a_script():
    """A file name from a pull request, or typed text, could otherwise end the command and start its own."""
    files = [*GITHUB.rglob("*.yml")]
    assert files
    for path in files:
        for number, line in enumerate(path.read_text().splitlines(), 1):
            pasted = FROM_OUTSIDE.search(line) and not A_SETTING.match(line)
            assert not pasted, f"{path.name}:{number}: {line.strip()}"


def test_every_workflow_limits_its_token():
    for path in (GITHUB / "workflows").glob("*.yml"):
        assert "\npermissions:\n  contents: read\n" in path.read_text(), path.name


def script(workflow: str, step: str) -> str:
    """The shell script of one step."""
    text = (
        (GITHUB / "workflows" / workflow).read_text().split(f"- name: {step}\n", 1)[1].split("run: |\n", 1)[1]
    )
    deep = len(text) - len(text.lstrip())
    lines = itertools.takewhile(
        lambda line: not line.strip() or line.startswith(" " * deep), text.splitlines()
    )
    return "\n".join(line[deep:] for line in lines)


def shell(text: str, folder: Path, **programs: str) -> tuple[subprocess.CompletedProcess, str]:
    """Run it as GitHub does, with these programs in place of the real ones."""
    (folder / "bin").mkdir(exist_ok=True)
    for name, body in programs.items():
        (folder / "bin" / name).write_text(f"#!/bin/bash\n{body}\n")
        (folder / "bin" / name).chmod(0o755)
    page = folder / "summary.md"
    page.write_text("")
    env = os.environ | {
        "PATH": f"{folder / 'bin'}:{os.environ['PATH']}",
        "GITHUB_STEP_SUMMARY": str(page),
        "FILE": "incidents/mine/incident.toml",
    }
    words = ["bash", "-e", "-o", "pipefail", "-c", text]
    return subprocess.run(words, cwd=folder, env=env, capture_output=True, text=True), page.read_text()


def test_a_mistake_in_your_file_is_told_on_the_page_of_the_run(tmp_path):
    done, page = shell(
        script("incidents.yml", "Check every command"),
        tmp_path,
        uv='echo "the incident file has unknown entries: redy" >&2; exit 2',
    )
    assert done.returncode == 2 and "unknown entries: redy" in page and "::error::" in done.stdout


def test_an_answer_of_the_incidents_workflow_is_green_and_shown(tmp_path):
    uv = 'while [ $# -gt 0 ]; do [ "$1" = --table ] && echo {} > "$2"; shift; done; echo "  DANGER x"; exit 1'
    both = f'case "$*" in *turning_point.play*) exit 0 ;; esac; {uv}'
    done, page = shell(script("incidents.yml", "Check every command"), tmp_path, uv=both)
    assert done.returncode == 0 and "DANGER x" in page


@pytest.mark.parametrize(
    "says, code, good", [("  DANGER    stop", 1, True), ("Traceback", 1, False), ("", 2, False)]
)
def test_only_a_danger_that_was_told_counts_as_the_right_answer(tmp_path, says, code, good):
    text = script("patch.yml", "Prove it").replace("${{ matrix.name }}", "failover solved, networks copied")
    text = text.replace("${{ matrix.run }}", "python")
    done, _ = shell(text, tmp_path, uv=f'echo "{says}"; exit {code}')
    assert (done.returncode == 0) == good


@pytest.mark.parametrize(
    "crash, good", [("", True), ("process didn't exit successfully: `x` (signal: 6, SIGABRT)", False)]
)
def test_a_crash_of_virtaxs_own_tests_is_not_forgotten(tmp_path, crash, good):
    """One slow test may be run again. A whole program that crashed names none of its tests."""
    text = (GITHUB.parent / "virtax-patch" / "build.sh").read_text()
    text = "tested() {" + text.split("tested() {", 1)[1].split("\n    }\n", 1)[0] + "\n}"
    cargo = f"""case "$*" in *--exact*) echo "test result: ok. 1 passed" ;;
    *) echo "test slow ... FAILED"; echo "{crash.replace("`", "")}"; exit 101 ;; esac"""
    done, _ = shell(f"work={tmp_path}\n{text}\ntested --package x", tmp_path, cargo=cargo)
    assert (done.returncode == 0) == good


def test_the_group_comparison_can_run_manually_without_starting_on_a_draft():
    workflow = (GITHUB / "workflows/group.yml").read_text()
    assert "workflow_dispatch:" in workflow
    assert "ready_for_review" in workflow
    comparison = workflow.split("  one-instant:\n")[1]
    assert "if: github.event_name == 'workflow_dispatch' || !github.event.pull_request.draft" in comparison
    assert 'how: ["", "--careless"]' in comparison
    assert "scripts/prove_group.py --captures 20" in comparison
    assert "actions/upload-artifact@" in comparison


@pytest.mark.parametrize("outcome", ["danger", "refusal", "crash"])
def test_learn_keeps_both_views_even_if_one_fails(tmp_path: Path, outcome: str) -> None:
    # Queue dead. The old audit can refuse. Exit 1 can mean either DANGER or an exception.
    run = """
    export FILE=incidents/postgres-queue/dead-thin.toml EXTRA=1 ROOM_IMAGE=local
    """ + script("learn.yml", "Keep the old answer, including any refusal")
    run += "\n" + script("learn.yml", "Learn and compare with the full description")
    program = """
    if [[ "$4" == turning_point.check ]]; then
        echo '{}' > runs/learn/old.json
        echo 'Do not trust this'
        exit 2
    fi
    [[ "$*" == *"--compare results/incidents/postgres-queue-dead.json"* ]] || exit 3
    while [[ $# -gt 0 ]]; do
        if [[ "$1" == --out ]]; then
            case "$2" in
                */state.json)
                    if [[ "$OUTCOME" == crash ]]; then exit 1; fi
                    if [[ "$OUTCOME" == refusal ]]; then
                        echo '{"certificate":{"certified":false}}' > "$2"
                        exit 2
                    fi ;;
            esac
            echo '{"certificate":{"certified":true}}' > "$2"
            echo 'DANGER roll it back'
            exit 1
        fi
        shift
    done
    exit 3
    """
    done, page = shell(run, tmp_path, uv=f"OUTCOME={outcome}\n{program}")
    assert done.returncode == (0 if outcome == "danger" else 1), done.stderr
    assert "Do not trust this" in (tmp_path / "runs/learn/old.txt").read_text()
    assert "nothing (exit 1)" in page and "DANGER roll it back" in page
    assert (tmp_path / "runs/learn/nothing.json").exists()


@pytest.mark.parametrize("comparison", [0, 1])
def test_learn_failover_checks_only_the_start_and_fails_on_disagreement(
    tmp_path: Path, comparison: int
) -> None:
    run = """
    export FILE=incidents/failover/incident-thin.toml EXTRA=1 ROOM_IMAGE=local
    """ + script("learn.yml", "Keep the old answer, including any refusal")
    run += "\n" + script("learn.yml", "Learn and compare with the full description")
    program = """
    case "$*" in
        *turning_point.check*) echo '{}' > runs/learn/old.json; exit 2 ;;
        *--compare*|*"--see nothing"*) exit 3 ;;
        *turning_point.learn*"--see state"*)
            echo '{"certificate":{"certified":true}}' > runs/learn/state.json
            exit 1 ;;
        "run python scripts/compare_failover.py runs/learn/state.json")
            echo 'compared the five commands'
            exit "$COMPARISON" ;;
        *) exit 3 ;;
    esac
    """
    done, page = shell(run, tmp_path, uv=f"COMPARISON={comparison}\n{program}")
    assert done.returncode == comparison, done.stderr
    assert "compared the five commands" in page
    assert "nothing" not in page
