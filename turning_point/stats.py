"""Small-sample statistics. Counts first; percentages only with their interval."""

from __future__ import annotations

from math import comb, sqrt


def wilson(passes: int, runs: int, z: float = 1.96) -> tuple[float, float]:
    """The 95% range for a success chance seen as `passes` out of `runs`."""
    if runs == 0:
        return 0.0, 1.0
    share = passes / runs
    spread = z * z / runs
    middle = (share + spread / 2) / (1 + spread)
    half = z * sqrt(share * (1 - share) / runs + spread / (4 * runs)) / (1 + spread)
    return max(0.0, middle - half), min(1.0, middle + half)


def fisher(better: int, better_runs: int, worse: int, worse_runs: int) -> float:
    """Chance of a gap at least this large if both really have the same success chance (one-sided)."""
    passes, runs = better + worse, better_runs + worse_runs
    ways = comb(runs, passes)
    top = min(better_runs, passes)
    return sum(comb(better_runs, k) * comb(worse_runs, passes - k) for k in range(better, top + 1)) / ways


def mcnemar(only_first: int, only_second: int) -> float:
    """Two arms sat the same exam. Exact two-sided test on the problems where they differ."""
    differ = only_first + only_second
    if differ == 0:
        return 1.0
    tail = sum(comb(differ, k) for k in range(min(only_first, only_second) + 1)) / 2**differ
    return min(1.0, 2 * tail)
