"""Draw docs/exam-light.svg and docs/exam-dark.svg from results/exam: python scripts/exam_chart.py

What each student passed, in the kinds of problem it had practised and in the others, with 95% ranges.
"""

from __future__ import annotations

import json
from pathlib import Path

from turning_point.report import PRACTISED
from turning_point.stats import wilson

ROOT = Path(__file__).parent.parent
STUDENTS = {"whole": "taught by whole copies", "files": "taught by disk copies", "base": "untrained"}
MODES = {  # text, quieter text, lines, and a colour for each student. Grey is the one that nobody taught.
    "light": ("#191919", "#59636e", "#d1d9e0", {"whole": "#257de0", "files": "#f47230", "base": "#8c959f"}),
    "dark": ("#efefef", "#9198a1", "#3d444d", {"whole": "#338ced", "files": "#e76624", "base": "#656c76"}),
}
LEFT, WIDTH, ROW, BAR = 196, 440, 30, 18


def counts() -> dict[bool, dict[str, tuple[int, int]]]:
    """For practised kinds and for the others: how many each student passed, of how many."""
    out: dict[bool, dict[str, tuple[int, int]]] = {True: {}, False: {}}
    for arm in STUDENTS:
        rows = [json.loads(line) for line in (ROOT / f"results/exam/{arm}.jsonl").read_text().splitlines()]
        for known in out:
            some = [row["passed"] for row in rows if (row["group"] in PRACTISED) == known]
            out[known][arm] = (sum(some), len(some))
    return out


def draw(mode: str) -> str:
    ink, quiet, line, colours = MODES[mode]
    title = "The exam: how many problems each version of the small model solved"
    out, y = [f'<text x="0" y="18" fill="{ink}" font-size="18" font-weight="600">{title}</text>'], 52
    for known, title in ((True, "Kinds of problem in the lessons"), (False, "New kinds of problem")):
        out.append(f'<text x="0" y="{y}" fill="{ink}" font-size="16" font-weight="600">{title}</text>')
        top = y + 14
        for step in range(5):
            x = LEFT + WIDTH * step / 4
            out.append(f'<path d="M{x} {top}V{top + 3 * ROW}" stroke="{line}"/>')
        for n, (arm, name) in enumerate(STUDENTS.items()):
            passed, of = counts()[known][arm]
            low, high = wilson(passed, of)[:2]
            at, end = top + n * ROW + (ROW - BAR) / 2, WIDTH * passed / of
            middle = at + BAR / 2
            out.append(f'<text x="{LEFT - 10}" y="{middle + 5}" fill="{ink}" text-anchor="end">{name}</text>')
            out.append(
                f'<path d="M{LEFT} {at}h{end - 4:.1f}q4 0 4 4v{BAR - 8}q0 4 -4 4h{4 - end:.1f}z" '
                f'fill="{colours[arm]}"/>'
            )
            a, b = LEFT + WIDTH * low, LEFT + WIDTH * high
            out.append(
                f'<path d="M{a:.1f} {middle}H{b:.1f}M{a:.1f} {middle - 4}v8M{b:.1f} {middle - 4}v8" '
                f'stroke="{ink}" stroke-width="1.5" fill="none"/>'
            )
            right = LEFT + WIDTH + 14
            label = f'<text x="{right}" y="{middle + 5}" fill="{ink}" font-weight="600">'
            out.append(f"{label}{passed} of {of}</text>")
        y = top + 3 * ROW + 38
    base = y - 22
    for step in range(5):
        x = LEFT + WIDTH * step / 4
        out.append(
            f'<text x="{x}" y="{base}" fill="{quiet}" font-size="14" text-anchor="middle">{step * 25}%</text>'
        )
    note = "Bars: share solved. Numbers: problems solved. Thin lines: 95% ranges. One training run each."
    out.append(f'<text x="0" y="{base + 28}" fill="{quiet}" font-size="14">{note}</text>')
    height = base + 40
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 724 {height}" width="724" height="{height}" '
        'role="img" aria-label="Exam problems passed by three students" font-size="15" '
        'font-family="-apple-system, Segoe UI, Helvetica, Arial, sans-serif">\n'
        + "\n".join(out)
        + "\n</svg>\n"
    )


if __name__ == "__main__":
    for mode in MODES:
        (ROOT / f"docs/exam-{mode}.svg").write_text(draw(mode))
