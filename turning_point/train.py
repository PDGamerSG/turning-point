"""Teach the student model verified next actions: LoRA training, then an adapter for llama-server.

Needs the `train` dependency group. One arm, or several one after another:

    uv run --group train python -m turning_point.train \\
        --examples whole.jsonl --base <Hugging Face repo or folder> --out adapters/whole
    uv run --group train python -m turning_point.train \\
        --examples whole.jsonl files.jsonl outcome.jsonl --base <...> --out adapters

Progress is saved every few updates. After an interruption, give the same command again: finished arms
are skipped and the unfinished one goes on where it was saved.
"""

from __future__ import annotations

import argparse
import gc
import hashlib
import json
import math
import random
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import gguf
import torch
from peft import LoraConfig, PeftModel, get_peft_model, get_peft_model_state_dict, set_peft_model_state_dict
from transformers import AutoModelForCausalLM, AutoTokenizer

from turning_point.dataset import Example, read_jsonl

LLAMA_CPP_NAMES = {"qwen2": "qwen2", "qwen3": "qwen3", "granite": "granite", "qwen3_5_text": "qwen35"}
"""Model families we can export, as transformers calls them and as llama.cpp calls them."""

ATTENTION_AND_MLP = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
RECURRENT = ["in_proj_qkv", "in_proj_z", "out_proj"]

CHECKPOINT = "checkpoint.pt"


@dataclass(frozen=True)
class Settings:
    """Everything that shapes the result. Every arm must use the same values."""

    rank: int = 16
    alpha: int = 32
    learning_rate: float = 1e-4
    epochs: int = 2
    batch: int = 4
    max_tokens: int = 4096
    seed: int = 0


@dataclass(frozen=True)
class Encoded:
    prompt: list[int]
    action: list[int]

    def __len__(self) -> int:
        return len(self.prompt) + len(self.action)


def encode(tokenizer: Any, example: Example) -> Encoded:
    """The tokens llama-server sees before the action, and the action with its end-of-turn token."""
    prompt = _render(tokenizer, example.messages, add_generation_prompt=True)
    whole = _render(tokenizer, [*example.messages, {"role": "assistant", "content": example.action}])
    after = tokenizer.encode(
        whole[whole.rindex(example.action) + len(example.action) :], add_special_tokens=False
    )
    if not after:
        raise ValueError("the chat template does not mark the end of an answer")
    action = tokenizer.encode(example.action, add_special_tokens=False)
    return Encoded(tokenizer.encode(prompt, add_special_tokens=False), [*action, after[0]])


def _render(tokenizer: Any, messages: Sequence[dict], **options: Any) -> str:
    # Thinking is off here because the client turns it off when it asks the server.
    return tokenizer.apply_chat_template(messages, tokenize=False, enable_thinking=False, **options)


def train(
    examples: Sequence[Example],
    base: str,
    out: str | Path,
    settings: Settings | None = None,
    *,
    device: str | None = None,
    max_updates: int | None = None,
    save_memory: bool = False,
    save_every: int = 10,
) -> dict:
    """Train one adapter, write it to `out`, and return the report that is also saved there.

    Work already saved in `out` is used only if it came from the same examples, model and settings.
    """
    settings = settings or Settings()
    device = device or best_device()
    out = Path(out)
    tokenizer = AutoTokenizer.from_pretrained(base)
    encoded = [encode(tokenizer, example) for example in examples]
    data = [one for one in encoded if len(one) <= settings.max_tokens]
    if not data:
        raise ValueError(f"no usable examples ({len(encoded)} given, limit {settings.max_tokens} tokens)")
    plan = _plan(len(data), settings)[:max_updates]
    identity = [str(base), device, asdict(settings), len(plan), [asdict(one) for one in data]]
    run = hashlib.sha256(json.dumps(identity).encode()).hexdigest()
    if finished := _finished(out, run):
        print(f"{out}: already finished", flush=True)
        return finished

    torch.manual_seed(settings.seed)
    model = _with_lora(base, settings, device, save_memory)
    weights = [weight for weight in model.parameters() if weight.requires_grad]
    optimizer = torch.optim.AdamW(weights, lr=settings.learning_rate, weight_decay=0.0)
    losses, tokens, earlier = _resume(out, run, model, optimizer)
    if losses:
        print(f"{out}: going on after update {len(losses)}", flush=True)

    began = time.monotonic()
    for done in range(len(losses), len(plan)):
        batch = [data[index] for index in plan[done]]
        loss = _update(model, batch, device)
        if not math.isfinite(loss):
            raise RuntimeError(f"the loss of update {done + 1} is {loss}")
        torch.nn.utils.clip_grad_norm_(weights, 1.0)
        for group in optimizer.param_groups:
            group["lr"] = settings.learning_rate * _pace(done, len(plan))
        optimizer.step()
        optimizer.zero_grad()
        losses.append(loss)
        tokens += sum(map(len, batch))
        seconds = earlier + time.monotonic() - began
        print(f"update {done + 1}/{len(plan)}  loss {loss:.3f}  {tokens / seconds:.0f} tokens/s", flush=True)
        if (done + 1) % save_every == 0:
            _save(out, run, model, optimizer, losses, tokens, seconds)

    seconds = earlier + time.monotonic() - began
    report = {
        "base": str(base),
        "settings": asdict(settings),
        "device": device,
        "examples": len(data),
        "left_out_too_long": len(encoded) - len(data),
        "updates": len(plan),
        "tokens": tokens,
        "seconds": round(seconds, 1),
        "tokens_per_second": round(tokens / seconds, 1),
        "seconds_per_update": round(seconds / len(plan), 2),
        "losses": [round(loss, 4) for loss in losses],
        "run": run,
    }
    out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out)
    export(model, out / "adapter.gguf")
    # The report comes last: where it exists, the adapter is complete.
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    (out / CHECKPOINT).unlink(missing_ok=True)
    return report


def _finished(out: Path, run: str) -> dict | None:
    try:
        report = json.loads((out / "report.json").read_text())
    except (OSError, ValueError):
        return None
    return report if report.get("run") == run and (out / "adapter.gguf").is_file() else None


def _save(
    out: Path,
    run: str,
    model: PeftModel,
    optimizer: torch.optim.Optimizer,
    losses: list[float],
    tokens: int,
    seconds: float,
) -> None:
    out.mkdir(parents=True, exist_ok=True)
    state = {
        "run": run,
        "weights": get_peft_model_state_dict(model),
        "optimizer": optimizer.state_dict(),
        "progress": (losses, tokens, seconds),
    }
    # Written beside the old one and then swapped, so a crash while saving loses nothing.
    torch.save(state, out / f"{CHECKPOINT}.new")
    (out / f"{CHECKPOINT}.new").replace(out / CHECKPOINT)


def _resume(
    out: Path, run: str, model: PeftModel, optimizer: torch.optim.Optimizer
) -> tuple[list[float], int, float]:
    """Load saved progress into the model and the optimizer, if it belongs to this run."""
    if not (out / CHECKPOINT).is_file():
        return [], 0, 0.0
    state = torch.load(out / CHECKPOINT, map_location="cpu", weights_only=True)
    if state["run"] != run:
        print(f"{out}: the saved progress is from another run and is not used", flush=True)
        return [], 0, 0.0
    set_peft_model_state_dict(model, state["weights"])
    optimizer.load_state_dict(state["optimizer"])
    return state["progress"]


def best_device() -> str:
    if torch.cuda.is_available():
        return "cuda"
    return "mps" if torch.backends.mps.is_available() else "cpu"


def _with_lora(base: str, settings: Settings, device: str, save_memory: bool) -> PeftModel:
    dtype = torch.float32 if device == "cpu" else torch.bfloat16
    model = AutoModelForCausalLM.from_pretrained(base, dtype=dtype)
    if model.config.model_type not in LLAMA_CPP_NAMES:
        raise ValueError(f"cannot export a {model.config.model_type} adapter to llama.cpp")
    model.config.use_cache = False
    if save_memory:
        model.activation_checkpointing_enable()
        model.enable_input_require_grads()
    lora = LoraConfig(
        r=settings.rank,
        lora_alpha=settings.alpha,
        target_modules=ATTENTION_AND_MLP + RECURRENT,
        task_type="CAUSAL_LM",
    )
    return get_peft_model(model.to(device), lora).train()


def _plan(count: int, settings: Settings) -> list[list[int]]:
    """Which examples go into which update. The same count and seed always give the same plan."""
    shuffle = random.Random(settings.seed)
    updates = []
    for _ in range(settings.epochs):
        order = list(range(count))
        shuffle.shuffle(order)
        updates += [order[start : start + settings.batch] for start in range(0, count, settings.batch)]
    return updates


def _pace(done: int, updates: int) -> float:
    """Share of the learning rate for the next update: a short rise, then a straight line towards zero."""
    rise = updates // 20 + 1
    return min((done + 1) / rise, (updates - done) / updates)


def _update(model: PeftModel, batch: Sequence[Encoded], device: str) -> float:
    """Add up gradients one example at a time, so no padding is needed. Only action tokens count."""
    total = sum(len(one.action) for one in batch)
    loss_sum = 0.0
    for one in batch:
        ids = torch.tensor([one.prompt + one.action], device=device)
        # The logits at position i predict token i + 1, so the last one is of no use.
        logits = model(input_ids=ids, logits_to_keep=len(one.action) + 1).logits[0, :-1].float()
        loss = torch.nn.functional.cross_entropy(logits, ids[0, -len(one.action) :], reduction="sum") / total
        loss.backward()
        loss_sum += loss.item()
    return loss_sum


def export(model: PeftModel, path: str | Path) -> None:
    """Write the LoRA weights as an adapter GGUF, as llama.cpp's own convert_lora_to_gguf.py does."""
    config = model.config
    name = LLAMA_CPP_NAMES[config.model_type]
    arch = next(key for key, value in gguf.MODEL_ARCH_NAMES.items() if value == name)
    names = gguf.get_tensor_name_map(arch, config.num_hidden_layers)
    if name == "qwen35" and config.linear_num_key_heads != config.linear_num_value_heads:
        raise ValueError("llama.cpp reorders the value heads of this model size; export is not supported")

    writer = gguf.GGUFWriter(path, name)
    writer.add_type(gguf.GGUFType.ADAPTER)
    writer.add_string(gguf.Keys.Adapter.TYPE, "lora")
    writer.add_float32(gguf.Keys.Adapter.LORA_ALPHA, float(model.peft_config["default"].lora_alpha))
    for key, weight in get_peft_model_state_dict(model).items():
        layer, _, half = key.removeprefix("base_model.model.").removesuffix(".weight").rpartition(".lora_")
        target = names.get_name(layer)
        if target is None:
            raise ValueError(f"llama.cpp has no name for {layer}")
        weight = weight.detach().float().cpu()
        if name == "granite" and half == "B" and layer.endswith(("q_proj", "k_proj")):
            heads = config.num_attention_heads if layer.endswith("q_proj") else config.num_key_value_heads
            weight = _rotary_order(weight, heads)
        writer.add_tensor(f"{target}.weight.lora_{half.lower()}", weight.contiguous().numpy())
    writer.write_header_to_file()
    writer.write_kv_data_to_file()
    writer.write_tensors_to_file()
    writer.close()


def _rotary_order(weight: torch.Tensor, heads: int) -> torch.Tensor:
    """llama.cpp stores the rows of query and key weights of Llama-like models in another order."""
    rows, columns = weight.shape
    return weight.reshape(heads, 2, rows // heads // 2, columns).swapaxes(1, 2).reshape(rows, columns)


def main() -> None:
    parser = argparse.ArgumentParser(description="Train LoRA adapters on verified next actions.")
    parser.add_argument("--examples", required=True, nargs="+", type=Path, help="JSONL files, one per arm")
    parser.add_argument(
        "--base", required=True, help="Hugging Face repo or local folder of the student model"
    )
    parser.add_argument(
        "--out",
        required=True,
        type=Path,
        help="folder for the adapter; with several arms, one folder in it each",
    )
    parser.add_argument("--seed", type=int, default=0, help="another start and order, for repeats")
    parser.add_argument("--epochs", type=int, default=Settings.epochs)
    parser.add_argument("--device", choices=["cuda", "mps", "cpu"], help="default: a GPU if there is one")
    parser.add_argument("--max-updates", type=int, help="stop early, to measure speed")
    parser.add_argument("--save-memory", action="store_true", help="slower, needs much less memory")
    parser.add_argument("--save-every", type=int, default=10, help="updates between two saves")
    given = parser.parse_args()

    # Read everything first: a missing or empty file must not surface in the middle of the night.
    arms = {path.stem: read_jsonl(path) for path in given.examples}
    if len(arms) < len(given.examples):
        parser.error("two example files have the same name")
    if empty := [arm for arm, examples in arms.items() if not examples]:
        parser.error(f"no examples for {', '.join(empty)}")
    counts = {arm: len(examples) for arm, examples in arms.items()}
    print("examples per arm:", counts, flush=True)
    if len(set(counts.values())) > 1:
        print("WARNING: the arms do not have the same number of examples", flush=True)

    for arm, examples in arms.items():
        report = train(
            examples,
            given.base,
            given.out / arm if len(arms) > 1 else given.out,
            Settings(seed=given.seed, epochs=given.epochs),
            device=given.device,
            max_updates=given.max_updates,
            save_memory=given.save_memory,
            save_every=given.save_every,
        )
        print(arm, json.dumps({key: value for key, value in report.items() if key != "losses"}), flush=True)
        gc.collect()
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        elif torch.backends.mps.is_available():
            torch.mps.empty_cache()


if __name__ == "__main__":
    main()
