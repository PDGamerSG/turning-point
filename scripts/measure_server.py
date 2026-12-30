"""How fast the student answers on this machine, and how much of a shared conversation is reused.

uv run python scripts/measure_server.py --model models/student.gguf --threads 4 --cpu
"""

from __future__ import annotations

import argparse
import asyncio
import json
import random
import time

from turning_point.agent import begin
from turning_point.model import LlamaModel, Message, serve

ANSWER = 45
"""Tokens per answer: what the 2B model used on trial problems."""


def talk(seed: int, turns: int) -> list[Message]:
    """A made-up conversation of about 500 tokens and 200 more per turn. No two seeds share its start."""
    draw = random.Random(seed)
    messages = begin(f"Ticket {draw.getrandbits(60)}: the export service is stuck.").messages
    for _ in range(turns):
        messages += turn(draw)
    return messages


def turn(draw: random.Random) -> list[Message]:
    log = "\n".join(
        f"12:{draw.randrange(60):02} worker-{draw.randrange(9)} job {draw.getrandbits(20)}" for _ in range(9)
    )
    command = f"I look at one more job.\n```bash\nexportctl show {draw.getrandbits(20)}\n```"
    return [{"role": "assistant", "content": command}, {"role": "user", "content": f"exit code 0\n{log}"}]


async def ask(model: LlamaModel, messages: list[Message], seed: int = 0) -> dict:
    body = {
        "messages": messages,
        "seed": seed,
        "temperature": 0.7,
        "max_tokens": ANSWER,
        "ignore_eos": True,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    began = time.monotonic()
    answer = await asyncio.to_thread(model._post, "/v1/chat/completions", body)
    usage = answer["usage"]
    return {
        "seconds": time.monotonic() - began,
        "prompt": usage["prompt_tokens"],
        "cached": (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0),
        **answer["timings"],
    }


def line(name: str, answers: list[dict]) -> dict:
    def mean(key: str) -> float:
        return sum(one[key] for one in answers) / len(answers)

    row = {
        "case": name,
        "prompt_tokens": round(mean("prompt")),
        "cached_tokens": [one["cached"] for one in answers],
        "read_tokens_per_second": round(mean("prompt_per_second"), 1),
        "write_tokens_per_second": round(mean("predicted_per_second"), 1),
        "seconds_per_answer": round(mean("seconds"), 2),
    }
    print(json.dumps(row), flush=True)
    return row


async def together(name: str, model: LlamaModel, talks: list[list[Message]]) -> dict:
    """Through the real client, which sends equal conversations as one request."""
    began = time.monotonic()
    calls = (
        model.reply(one, seed=seed, temperature=0.7, max_tokens=ANSWER) for seed, one in enumerate(talks)
    )
    answers = await asyncio.gather(*calls)
    wall = time.monotonic() - began
    row = {
        "case": name,
        "prompt_tokens": answers[0].prompt_tokens,
        "cached_tokens": [one.cached_tokens for one in answers],
        "tokens_per_answer": round(sum(one.tokens for one in answers) / len(answers)),
        "wall_seconds": round(wall, 2),
        "seconds_per_answer": round(wall / len(answers), 2),
    }
    print(json.dumps(row), flush=True)
    return row


async def main() -> None:
    options = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    options.add_argument("--model", required=True)
    options.add_argument("--adapter")
    options.add_argument("--threads", type=int)
    options.add_argument("--parallel", type=int, default=4)
    options.add_argument("--cpu", action="store_true", help="do not use a GPU")
    options.add_argument("--out", help="also write the rows to this JSON file")
    given = options.parse_args()
    many = given.parallel
    server = serve(
        given.model, adapter=given.adapter, parallel=many, threads=given.threads, gpu=not given.cpu
    )
    async with server as model:
        rows = [line("one, nothing cached", [await ask(model, talk(1, 5))])]
        rows.append(line("one, same conversation again", [await ask(model, talk(1, 5), 1)]))
        draw, growing, steps = random.Random(2), talk(1, 5), []
        for seed in range(5):
            growing = growing + turn(draw)
            steps.append(await ask(model, growing, seed))
        rows.append(line("one, conversation grows by a turn (an agent step)", steps))
        rows.append(await together(f"{many} at once, same cached conversation", model, [growing] * many))
        rows.append(await together(f"{many} at once, same new conversation", model, [talk(3, 5)] * many))
        rows.append(
            await together(
                f"{many} at once, all different and new", model, [talk(10 + i, 5) for i in range(many)]
            )
        )
    if given.out:
        with open(given.out, "w") as file:
            json.dump({"model": given.model, "threads": given.threads, "rows": rows}, file, indent=2)


if __name__ == "__main__":
    asyncio.run(main())
