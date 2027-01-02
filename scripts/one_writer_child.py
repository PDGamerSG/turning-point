"""Run the ordinary learner and let the owner ask for stacks if machine starts stop."""

import asyncio
import faulthandler
import signal
import sys

from turning_point import check, learn


def stacks() -> None:
    for task in asyncio.all_tasks():
        asyncio.print_call_graph(task, file=sys.stderr)


async def main() -> int:
    faulthandler.register(signal.SIGUSR2)
    asyncio.get_running_loop().add_signal_handler(signal.SIGUSR1, stacks)
    return await learn.main()


if __name__ == "__main__":
    check.started(main)
