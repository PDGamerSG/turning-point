# Turning Point

A training ground for AI agents that operate live software, built on [Virtax](https://virtax.dev).

An agent practises inside a real running machine. After every step we save the whole machine: memory, processes and disk. We then copy it, try other next actions from the same moment, and learn which action lost the task. A small open model is trained on those choices and sits an exam on problems it has never seen.

**Status:** being built for the Virtax holiday hackathon. Nothing here is a result yet. See [docs/design.md](docs/design.md).
