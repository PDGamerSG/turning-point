"""A tiny random model is trained on the CPU. Needs the `train` dependency group, no network."""

import json
from dataclasses import replace

import pytest

pytest.importorskip("peft", reason="needs the train dependency group")

import gguf
import torch
from tokenizers import Tokenizer, decoders, models, pre_tokenizers
from transformers import PreTrainedTokenizerFast, Qwen2Config, Qwen2ForCausalLM

from turning_point.agent import begin
from turning_point.dataset import Count, Example, write_jsonl
from turning_point.train import Settings, _pace, _plan, _update, _with_lora, encode, main, train

TEMPLATE = (
    "{% for m in messages %}<|im_start|>{{ m.role }}\n{{ m.content }}<|im_end|>\n{% endfor %}"
    "{% if add_generation_prompt %}<|im_start|>assistant\n"
    "{% if enable_thinking is defined and enable_thinking is false %}<think>\n\n</think>\n\n{% endif %}"
    "{% endif %}"
)


def example(seed: int, command: str) -> Example:
    messages = begin(f"problem {seed}").messages[1:]
    action = f"I look.\n```bash\n{command}\n```"
    return Example("whole", "a", seed, 0, messages, action, Count(4, 4), Count(4, 4))


@pytest.fixture(scope="module")
def base(tmp_path_factory) -> str:
    """A two-layer Qwen2 with random weights that reads single bytes."""
    folder = tmp_path_factory.mktemp("base")
    letters = {letter: i for i, letter in enumerate(sorted(pre_tokenizers.ByteLevel.alphabet()))}
    tokenizer = Tokenizer(models.BPE(vocab=letters, merges=[]))
    tokenizer.pre_tokenizer = pre_tokenizers.ByteLevel(add_prefix_space=False)
    tokenizer.decoder = decoders.ByteLevel()
    fast = PreTrainedTokenizerFast(tokenizer_object=tokenizer, eos_token="<|im_end|>")
    fast.add_special_tokens({"additional_special_tokens": ["<|im_start|>"]})
    fast.chat_template = TEMPLATE
    fast.save_pretrained(folder)
    torch.manual_seed(0)
    config = Qwen2Config(
        vocab_size=len(fast),
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=2,
        tie_word_embeddings=True,
    )
    Qwen2ForCausalLM(config).save_pretrained(folder)
    return str(folder)


def test_encoding_splits_the_prompt_from_the_action(base):
    from transformers import AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(base)
    one = encode(tokenizer, example(1, "svc status"))
    no_thinking = "<think>\n\n</think>\n\n"  # exactly what the server adds when thinking is off
    assert tokenizer.decode(one.prompt).endswith("problem 1<|im_end|>\n<|im_start|>assistant\n" + no_thinking)
    assert tokenizer.decode(one.action) == "I look.\n```bash\nsvc status\n```<|im_end|>"


def test_only_action_tokens_shape_the_loss(base):
    from transformers import AutoTokenizer

    settings = Settings(rank=4, alpha=8)
    model = _with_lora(base, settings, "cpu", False)
    one = encode(AutoTokenizer.from_pretrained(base), example(1, "svc status"))
    ids = torch.tensor([one.prompt + one.action])
    labels = ids.clone()
    labels[0, : len(one.prompt)] = -100
    with torch.no_grad():
        expected = model(input_ids=ids, labels=labels).loss.item()
    assert _update(model, [one], "cpu") == pytest.approx(expected, rel=1e-4)


def test_training_lowers_the_loss_and_writes_an_adapter(base, tmp_path):
    settings = Settings(rank=4, alpha=8, learning_rate=0.02, epochs=20, batch=2)
    examples = [example(i, f"svc show {i}") for i in range(4)]
    report = train(examples, base, tmp_path / "out", settings, device="cpu")
    assert report["updates"] == 40
    assert report["losses"][-1] < report["losses"][0] - 0.2
    assert json.loads((tmp_path / "out/report.json").read_text())["examples"] == 4

    file = gguf.GGUFReader(tmp_path / "out/adapter.gguf")
    shapes = {tensor.name: tuple(tensor.data.shape) for tensor in file.tensors}
    assert file.fields["general.type"].contents() == "adapter"
    assert file.fields["adapter.lora.alpha"].contents() == 8
    assert len(shapes) == 2 * 7 * 2  # layers, matrices, halves
    assert shapes["blk.0.attn_k.weight.lora_a"] == (4, 32)
    assert shapes["blk.0.attn_k.weight.lora_b"] == (16, 4)


def test_the_same_seed_gives_the_same_adapter(base, tmp_path):
    settings = Settings(rank=4, alpha=8, epochs=1, batch=2)
    examples = [example(i, "svc status") for i in range(4)]
    for name in ("one", "two"):
        train(examples, base, tmp_path / name, settings, device="cpu")
    one, two = ((tmp_path / name / "adapter.gguf").read_bytes() for name in ("one", "two"))
    assert one == two


def test_saving_memory_does_not_change_the_result(base, tmp_path):
    settings = Settings(rank=4, alpha=8, learning_rate=0.01, epochs=3, batch=2)
    examples = [example(i, f"svc show {i}") for i in range(4)]
    plain = train(examples, base, tmp_path / "plain", settings, device="cpu")
    saving = train(examples, base, tmp_path / "saving", settings, device="cpu", save_memory=True)
    assert saving["losses"] == pytest.approx(plain["losses"], abs=1e-3)


def test_an_interrupted_run_goes_on_and_ends_the_same(base, tmp_path, monkeypatch):
    settings = Settings(rank=4, alpha=8, learning_rate=0.01, epochs=4, batch=2)
    examples = [example(i, f"svc show {i}") for i in range(4)]
    whole = train(examples, base, tmp_path / "whole", settings, device="cpu")

    calls = 0

    def power_cut(*args):
        nonlocal calls
        calls += 1
        if calls == 6:
            raise KeyboardInterrupt
        return _update(*args)

    monkeypatch.setattr("turning_point.train._update", power_cut)
    with pytest.raises(KeyboardInterrupt):
        train(examples, base, tmp_path / "cut", settings, device="cpu", save_every=2)
    assert not (tmp_path / "cut/report.json").exists()
    resumed = train(examples, base, tmp_path / "cut", settings, device="cpu", save_every=2)
    assert calls == 6 + 4  # updates 5 to 8; the save was after update 4
    assert resumed["losses"] == whole["losses"]
    one, two = ((tmp_path / name / "adapter.gguf").read_bytes() for name in ("whole", "cut"))
    assert one == two
    assert not (tmp_path / "cut/checkpoint.pt").exists()

    assert train(examples, base, tmp_path / "cut", settings, device="cpu") == resumed
    assert calls == 10  # a finished run is not done again


def test_saved_progress_of_other_examples_is_not_used(base, tmp_path, capsys):
    settings = Settings(rank=4, alpha=8, epochs=1, batch=1)
    train([example(1, "ls"), example(2, "ls")], base, tmp_path, settings, device="cpu", save_every=1)
    torch.save(
        {"run": "other", "weights": {}, "optimizer": {}, "progress": ([1.0], 1, 1.0)},
        tmp_path / "checkpoint.pt",
    )
    report = train([example(3, "ls"), example(4, "ls")], base, tmp_path, settings, device="cpu")
    assert len(report["losses"]) == 2
    assert "from another run" in capsys.readouterr().out


def test_the_command_trains_the_arms_one_after_another(base, tmp_path, monkeypatch):
    files = [tmp_path / f"{arm}.jsonl" for arm in ("whole", "files")]
    for number, file in enumerate(files):
        write_jsonl(file, [example(number, "ls")])
    words = [
        "--examples",
        *map(str, files),
        "--base",
        base,
        "--out",
        str(tmp_path / "out"),
        "--device",
        "cpu",
    ]
    monkeypatch.setattr("sys.argv", ["train", *words])
    main()
    assert all((tmp_path / "out" / arm / "adapter.gguf").is_file() for arm in ("whole", "files"))
    files[1].write_text("")
    with pytest.raises(SystemExit):
        main()


def test_long_examples_are_counted_not_cut(base, tmp_path):
    settings = Settings(rank=4, epochs=1, max_tokens=120)
    examples = [example(1, "ls"), example(2, "echo " + "x" * 200)]
    report = train(examples, base, tmp_path, settings, device="cpu", max_updates=1)
    assert (report["examples"], report["left_out_too_long"]) == (1, 1)
    with pytest.raises(ValueError, match="no usable examples"):
        train(examples, base, tmp_path, replace(settings, max_tokens=5), device="cpu")


def test_every_example_is_used_once_per_epoch():
    updates = _plan(10, Settings(epochs=2, batch=4))
    assert [len(update) for update in updates] == [4, 4, 2] * 2
    for epoch in (updates[:3], updates[3:]):
        assert sorted(index for update in epoch for index in update) == list(range(10))
    assert updates[:3] != updates[3:]


def test_the_learning_rate_rises_then_falls_and_is_never_zero():
    paces = [_pace(done, 100) for done in range(100)]
    assert paces.index(max(paces)) == 5
    assert min(paces) > 0
