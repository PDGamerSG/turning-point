import re
from pathlib import Path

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


def test_the_group_comparison_can_run_manually_without_starting_on_a_draft():
    workflow = (GITHUB / "workflows/group.yml").read_text()
    assert "workflow_dispatch:" in workflow
    assert "ready_for_review" in workflow
    comparison = workflow.split("  one-instant:\n")[1]
    assert "if: github.event_name == 'workflow_dispatch' || !github.event.pull_request.draft" in comparison
    assert 'how: ["", "--careless"]' in comparison
    assert "scripts/prove_group.py --captures 20" in comparison
    assert "actions/upload-artifact@" in comparison
