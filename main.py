"""Start the game (in Panda3D). ``--help`` lists the developer options.

With no options: the big map, from the start screen (pick male or female).
RF-2a: the top-down Pygame game, its scenarios and layouts V1 to V4 are gone
(git tag before-rf2 has them).
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from debug_tools import SPEEDS
from layout_prototypes import LAYOUTS_BY_NAME


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Toilet Waiting Simulator")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="developer tools: panel, pause, frame steps, speed (number keys)",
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
    parser.add_argument(
        "--layout",
        choices=sorted(LAYOUTS_BY_NAME),
        default=None,
        metavar="NAME",
        help="R1d: start in the V5 men's restroom (with NPCs) instead of the big map",
    )
    parser.add_argument(
        "--map",
        nargs="?",
        const="male",
        choices=("male", "female"),
        default=None,
        help="M1b: skip the start screen: at your desk on 2F of the big map, "
        "male or female",
    )
    parser.add_argument(
        "--no-mouse-look",
        dest="mouse_look",
        action="store_false",
        help="A1: look round by dragging with the left button instead of just "
        "moving the mouse",
    )
    parser.add_argument(
        "--mouse-speed",
        type=float,
        default=1.0,
        metavar="X",
        help="A2a.1: how fast the mouse turns the view (1 is usual, 0.5 half "
        "as fast, 2 twice)",
    )
    args = parser.parse_args(argv)
    if not 0.1 <= args.mouse_speed <= 10:
        parser.error("--mouse-speed: from 0.1 to 10")
    if args.layout is not None and args.map is not None:
        parser.error("--layout and --map cannot be used together")
    # The tools are there only when asked for (A2c).
    args.debug = args.debug or args.speed != 1
    return args


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    try:
        import panda3d.core  # noqa: F401
    except ImportError:
        raise SystemExit(
            "The game needs Panda3D: python -m pip install -r requirements.txt"
        ) from None
    from frontend3d.game3d import Game3D

    Game3D(args.layout, args.seed, big_map=args.map, mouse_look=args.mouse_look,
           mouse_speed=args.mouse_speed, debug=args.debug, speed=args.speed).run()


if __name__ == "__main__":
    main()
