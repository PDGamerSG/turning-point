import random

import pytest

from turning_point.agent import begin
from turning_point.dataset import (
    Choice,
    Count,
    Example,
    Pair,
    Tried,
    even_arms,
    from_attempts,
    good_actions,
    pairs,
    read_jsonl,
    write_jsonl,
)


def act(command: str, why: str = "I look.") -> str:
    return f"{why}\n```bash\n{command}\n```"


def tried(command: str, passes: int, copies: int = 4, why: str = "I look.") -> Tried:
    return Tried(act(command, why), Count(1, 2), Count(passes, copies))


def choice(*options: Tried, family: str = "a", seed: int = 1, step: int = 0, arm: str = "whole") -> Choice:
    return Choice(arm, family, seed, step, begin(f"problem {family} {seed}").messages, list(options))


def example(family: str, seed: int, arm: str = "whole") -> Example:
    messages = begin(f"problem {family} {seed}").messages
    return Example(arm, family, seed, 0, messages, act("svc status"), Count(1, 2), Count(4, 4), 0.0)


def test_only_the_next_action_is_exported_with_its_counts():
    [one] = good_actions([choice(tried("svc status", 4), tried("svc restart", 0))])
    assert one.action == act("svc status")
    assert (one.first, one.fresh) == (Count(1, 2), Count(4, 4))
    assert one.messages == begin("problem a 1").messages


def test_a_look_at_the_state_is_good_even_when_every_action_works():
    found = good_actions([choice(tried("svc status", 4), tried("svc list", 4))], per_choice=2)
    assert {one.action for one in found} == {act("svc status"), act("svc list")}


def test_weak_or_barely_measured_actions_are_left_out():
    assert good_actions([choice(tried("svc status", 1))]) == []
    assert good_actions([choice(tried("svc status", 3, copies=3))]) == []
    assert good_actions([choice(Tried("The service is stuck.", Count(2, 2), Count(4, 4)))]) == []


def test_max_behind_lets_in_actions_close_to_the_best():
    moment = choice(tried("svc status", 4), tried("svc list", 3))
    assert len(good_actions([moment], per_choice=9)) == 1
    found = good_actions([moment], per_choice=9, max_behind=0.25)
    assert sorted(one.behind for one in found) == [0.0, 0.25]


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


def test_repeats_are_dropped_in_any_order_and_the_best_measured_one_stays():
    moments = [
        choice(tried("svc status", 4, why="First words.")),
        choice(tried("svc status", 8, copies=8, why="Other words.")),
        choice(tried("svc status", 4), seed=2),
    ]
    found = good_actions(moments)
    assert [one.fresh.copies for one in found] == [8, 4]
    for _ in range(5):
        random.shuffle(moments)
        assert good_actions(moments) == found


def test_actions_of_a_passed_attempt_all_count_as_good():
    talk = [*begin("p").messages]
    talk += [{"role": "assistant", "content": act("ls")}, {"role": "user", "content": "exit code 0"}]
    talk += [{"role": "assistant", "content": "DONE"}]
    assert [one.action for one in from_attempts("outcome", "a", 1, talk, True)] == [act("ls"), "DONE"]
    assert from_attempts("outcome", "a", 1, talk, False) == []


def test_arms_get_the_same_number_from_every_family_and_nothing_twice():
    arms = {
        "whole": [example("a", i) for i in range(9)] + [example("b", i) for i in range(3)],
        "files": [example("a", i) for i in range(5)] * 2 + [example("b", i) for i in range(8)],
    }
    even = even_arms(arms)
    for examples in even.values():
        assert [one.family for one in examples] == ["a"] * 5 + ["b"] * 3
        assert len({one.seed for one in examples if one.family == "a"}) == 5
    assert even == even_arms({arm: examples[::-1] for arm, examples in arms.items()})
    assert [one.family for one in even_arms(arms, limit=4)["whole"]] == ["a", "a", "b", "b"]
    assert len(even_arms(arms, limit=7)["files"]) == 7


def test_a_family_missing_from_one_arm_is_used_by_none():
    even = even_arms({"whole": [example("a", 1), example("b", 1)], "files": [example("a", 1)]})
    assert [len(examples) for examples in even.values()] == [1, 1]


def test_jsonl_round_trip(tmp_path):
    moment = choice(tried("echo 'é\n'", 4), tried("svc restart", 0))
    for kind, items in {
        Choice: [moment],
        Example: good_actions([moment]),
        Pair: pairs([moment]),
    }.items():
        write_jsonl(tmp_path / "x.jsonl", items)
        assert read_jsonl(tmp_path / "x.jsonl", kind) == items


def test_impossible_counts_are_refused():
    with pytest.raises(ValueError, match="impossible"):
        Count(3, 2)
