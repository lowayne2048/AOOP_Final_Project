"""Start the game. ``--help`` lists the developer options (07T-2a)."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from debug_tools import SPEEDS


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Toilet Waiting Simulator")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="developer tools: overlay, pause, frame steps, speed (keys 1-6)",
    )
    parser.add_argument(
        "--seed", type=int, default=None, help="fixed random seed (same NPCs each time)"
    )
    parser.add_argument(
        "--speed",
        type=int,
        choices=SPEEDS,
        default=1,
        help="starting speed; anything but 1 turns on --debug",
    )
    args = parser.parse_args(argv)
    args.debug = args.debug or args.speed != 1
    return args


def main(argv: Sequence[str] | None = None) -> None:
    from game import Game

    args = parse_args(argv)
    Game(debug=args.debug, seed=args.seed, speed=args.speed).run()


if __name__ == "__main__":
    main()
