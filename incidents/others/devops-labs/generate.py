"""Write the same runbook for every directory in the pinned Linux course."""

from pathlib import Path
from sys import argv

TEMPLATE = """\
name = "linux-{name}"
image = "devops-labs"
ready = "docker info"
arm = ["docker load -q -i /incident/server.tar", "/opt/labs/linux-lab/lab start {name}"]
state = "python3 /incident/course.py state"
probe = "python3 /incident/course.py checks"
passes = "/opt/labs/linux-lab/lab verify"
command_seconds = 180
settle_seconds = 90
quiet_seconds = 2
wait_seconds = 25

moves = [
    {{ say = "reference fix", run = "/opt/labs/linux-lab/lab solve" }},
    {{ say = "restart the services", run = "python3 /incident/course.py restart" }},
    {{ say = "restart the server", run = "docker restart lnx-srv{client}" }},
]
"""


def generate(scenarios: Path, out: Path) -> None:
    out.mkdir(exist_ok=True, parents=True)
    for lab in sorted(scenarios.glob("*/")):
        client = " lnx-client" if "  client:" in (lab / "compose.yml").read_text().splitlines() else ""
        (out / f"{lab.name[:2]}.toml").write_text(TEMPLATE.format(name=lab.name, client=client))


if __name__ == "__main__":
    generate(Path(__file__).parent / ".source/linux-lab/scenarios", Path(argv[1]))
