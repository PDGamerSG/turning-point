"""Teach the student model verified next actions: LoRA training, then an adapter for llama-server.

Needs the `train` dependency group:

    uv run --group train python -m turning_point.train \\
        --examples whole.jsonl --base <Hugging Face repo or folder> --out adapters/whole
"""

from __future__ import annotations

import argparse
import json
import random
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import gguf
import torch
from peft import LoraConfig, PeftModel, get_peft_model, get_peft_model_state_dict
from transformers import AutoModelForCausalLM, AutoTokenizer

from turning_point.dataset import Example, read_jsonl

LLAMA_CPP_NAMES = {"qwen2": "qwen2", "qwen3": "qwen3", "granite": "granite", "qwen3_5_text": "qwen35"}
"""Model families we can export, as transformers calls them and as llama.cpp calls them."""

ATTENTION_AND_MLP = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]
RECURRENT = ["in_proj_qkv", "in_proj_z", "out_proj"]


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
) -> dict:
    """Train one adapter, write it to `out`, and return the report that is also saved there."""
    settings = settings or Settings()
    device = device or ("mps" if torch.backends.mps.is_available() else "cpu")
    out = Path(out)
    tokenizer = AutoTokenizer.from_pretrained(base)
    encoded = [encode(tokenizer, example) for example in examples]
    data = [one for one in encoded if len(one) <= settings.max_tokens]
    if not data:
        raise ValueError(f"no usable examples ({len(encoded)} given, limit {settings.max_tokens} tokens)")

    torch.manual_seed(settings.seed)
    model = _with_lora(base, settings, device, save_memory)
    plan = _plan(len(data), settings)[:max_updates]
    weights = [weight for weight in model.parameters() if weight.requires_grad]
    optimizer = torch.optim.AdamW(weights, lr=settings.learning_rate, weight_decay=0.0)
    schedule = torch.optim.lr_scheduler.LambdaLR(optimizer, lambda done: _pace(done, len(plan)))

    losses: list[float] = []
    tokens = 0
    began = time.monotonic()
    for number, group in enumerate(plan, 1):
        batch = [data[index] for index in group]
        losses.append(_update(model, batch, device))
        torch.nn.utils.clip_grad_norm_(weights, 1.0)
        optimizer.step()
        schedule.step()
        optimizer.zero_grad()
        tokens += sum(map(len, batch))
        seconds = time.monotonic() - began
        print(
            f"update {number}/{len(plan)}  loss {losses[-1]:.3f}  {tokens / seconds:.0f} tokens/s", flush=True
        )

    seconds = time.monotonic() - began
    report = {
        "base": base,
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
    }
    out.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(out)
    export(model, out / "adapter.gguf")
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def _with_lora(base: str, settings: Settings, device: str, save_memory: bool) -> PeftModel:
    dtype = torch.bfloat16 if device == "mps" else torch.float32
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
    parser = argparse.ArgumentParser(description="Train a LoRA adapter on verified next actions.")
    parser.add_argument("--examples", required=True, help="JSONL file of dataset.Example")
    parser.add_argument(
        "--base", required=True, help="Hugging Face repo or local folder of the student model"
    )
    parser.add_argument("--out", required=True, help="folder for the adapter and the report")
    parser.add_argument("--device", choices=["mps", "cpu"], help="default: the Apple GPU if there is one")
    parser.add_argument("--max-updates", type=int, help="stop early, to measure speed")
    parser.add_argument("--save-memory", action="store_true", help="slower, needs much less memory")
    options = parser.parse_args()
    report = train(
        read_jsonl(options.examples, Example),
        options.base,
        options.out,
        device=options.device,
        max_updates=options.max_updates,
        save_memory=options.save_memory,
    )
    print(json.dumps({key: value for key, value in report.items() if key != "losses"}, indent=2))


if __name__ == "__main__":
    main()
