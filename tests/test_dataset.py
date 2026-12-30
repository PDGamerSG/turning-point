import pytest

from turning_point.agent import begin
from turning_point.dataset import (
    Choice,
    Count,
    Example,
    Pair,
    Tried,
    distinct,
    example,
    from_attempts,
    pairs,
    read_jsonl,
    verified,
    write_jsonl,
)


def act(command: str, why: str = "I look.") -> str:
    return f"{why}\n```bash\n{command}\n```"


def tried(command: str, passes: int, copies: int = 4, why: str = "I look.") -> Tried:
    return Tried(act(command, why), Count(1, 2), Count(passes, copies))


def choice(*options: Tried, family: str = "a", seed: int = 1, step: int = 0, arm: str = "whole") -> Choice:
    return Choice(arm, family, seed, step, begin(f"problem {family} {seed}").messages, list(options))


def test_pairs_need_a_large_gap_on_fresh_copies():
    moment = choice(tried("svc status", 4), tried("svc list", 3), tried("svc restart", 0))
    assert {(one.chosen, one.rejected) for one in pairs([moment])} == {
        (act("svc status"), act("svc restart")),
        (act("svc list"), act("svc restart")),
    }
    assert len(pairs([moment], min_gap=0.25)) == 3
    assert len(pairs([moment], min_gap=1.0)) == 1
    lucky = Tried(act("svc status"), Count(2, 2), Count(0, 4))
    assert pairs([choice(lucky, tried("svc restart", 0))]) == []


def test_actions_of_a_passed_attempt_all_count_as_good():
    talk = [*begin("p").messages]
    talk += [{"role": "assistant", "content": act("ls")}, {"role": "user", "content": "exit code 0"}]
    talk += [{"role": "assistant", "content": "DONE"}]
    assert [one.action for one in from_attempts("outcome", "a", 1, talk, True)] == [act("ls"), "DONE"]
    assert from_attempts("outcome", "a", 1, talk, False) == []


def test_jsonl_round_trip(tmp_path):
    moment = choice(tried("echo 'é\n'", 4), tried("svc restart", 0))
    for kind, items in {
        Choice: [moment],
        Example: [example(moment, one) for one in verified(moment)],
        Pair: pairs([moment]),
    }.items():
        write_jsonl(tmp_path / "x.jsonl", items)
        assert read_jsonl(tmp_path / "x.jsonl", kind) == items


def test_impossible_counts_are_refused():
    with pytest.raises(ValueError, match="impossible"):
        Count(3, 2)


def test_only_fresh_copies_decide_what_is_verified():
    lucky = Tried(act("svc restart"), Count(4, 4), Count(1, 4))
    assert verified(choice(lucky)) == []
    assert verified(choice(tried("svc status", 3, copies=3))) == []
    assert verified(choice(Tried("The service is stuck.", Count(2, 2), Count(4, 4)))) == []


def test_equally_good_actions_come_with_the_most_natural_one_first():
    rare = Tried(act("svc list"), Count(1, 1), Count(4, 4))
    usual = Tried(act("svc status"), Count(3, 3), Count(4, 4))
    weaker = Tried(act("svc logs"), Count(4, 4), Count(3, 4))
    assert verified(choice(rare, weaker, usual)) == [usual, rare]


def test_repeats_are_dropped_in_any_order():
    moments = [
        choice(tried("svc status", 4, why=why), seed=seed) for why in ("I look.", "Look.") for seed in (1, 2)
    ]
    made = [example(one, verified(one)[0]) for one in moments]
    assert [one.seed for one in distinct(made)] == [1, 2]
    assert distinct(made) == distinct(made[::-1])
