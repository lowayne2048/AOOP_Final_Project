"""Start the game. ``--help`` lists the developer options (07T-2a, 07T-2b)."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from debug_tools import SPEEDS
from layout_prototypes import LAYOUTS_BY_NAME, list_layouts
from scenarios import SCENARIOS, SCENARIOS_BY_NAME

# A1: the layout played in Panda3D (V1 to V4 stay in Pygame, as they were).
LAYOUT_3D = "V5"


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
    parser.add_argument(
        "--scenario",
        choices=sorted(SCENARIOS_BY_NAME),
        default=None,
        metavar="NAME",
        help="start in a fixed scenario (turns on --debug); see --list-scenarios",
    )
    parser.add_argument(
        "--list-scenarios",
        action="store_true",
        help="list the scenarios and exit",
    )
    parser.add_argument(
        "--layout",
        choices=sorted(LAYOUTS_BY_NAME),
        default=None,
        metavar="NAME",
        help="R1d: start in a candidate men's restroom layout: V5 in 3D with "
        "NPCs, V1-V4 in Pygame with none; see --list-layouts",
    )
    parser.add_argument(
        "--list-layouts",
        action="store_true",
        help="list the candidate restroom layouts and exit",
    )
    parser.add_argument(
        "--map",
        nargs="?",
        const="male",
        choices=("male", "female"),
        default=None,
        help="M1b: start at your desk on 2F of the big map (a whole floor in "
        "one map, in 3D, no NPCs yet); male or female",
    )
    parser.add_argument(
        "--pygame",
        action="store_true",
        help="A1: --map and --layout V5 in the old Pygame first person, with "
        "the developer tools, instead of Panda3D",
    )
    parser.add_argument(
        "--no-mouse-look",
        dest="mouse_look",
        action="store_false",
        help="A1: in Panda3D, look round by dragging with the left button "
        "instead of just moving the mouse",
    )
    parser.add_argument(
        "--mouse-speed",
        type=float,
        default=1.0,
        metavar="X",
        help="A2a.1: how fast the mouse turns the view in Panda3D (1 is "
        "usual, 0.5 half as fast, 2 twice)",
    )
    args = parser.parse_args(argv)
    if not 0.1 <= args.mouse_speed <= 10:
        parser.error("--mouse-speed: from 0.1 to 10")
    starts = [name for name in ("layout", "scenario", "map") if getattr(args, name) is not None]
    if len(starts) > 1:
        parser.error(f"--{starts[0]} and --{starts[1]} cannot be used together")
    args.in_3d = not args.pygame and (args.map is not None or args.layout == LAYOUT_3D)
    if args.in_3d and (args.debug or args.speed != 1):
        option = "--speed" if args.speed != 1 else "--debug"
        parser.error(f"{option}: the 3D view has no developer tools yet; add --pygame to use them")
    args.debug = (
        args.debug
        or args.speed != 1
        or args.scenario is not None
        or args.layout is not None
        or args.map is not None
    )
    return args


def list_scenarios() -> str:
    """Every scenario's name and what it shows, one block each."""
    blocks = []
    for scenario in SCENARIOS:
        known = f"  [known issue: {scenario.known_issue}]" if scenario.known_issue else ""
        blocks.append(f"{scenario.name}{known}\n    {scenario.description}")
    return "\n".join(blocks)


def play_in_3d(args: argparse.Namespace) -> None:
    """A1: the big map or the V5 restroom, drawn by Panda3D."""
    try:
        import panda3d.core  # noqa: F401
    except ImportError:
        raise SystemExit(
            "The 3D view needs Panda3D: python -m pip install -r requirements.txt\n"
            "(or add --pygame for the old first person)"
        ) from None
    from frontend3d.game3d import Game3D

    Game3D(args.layout, args.seed, big_map=args.map, mouse_look=args.mouse_look,
           mouse_speed=args.mouse_speed).run()


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    if args.list_scenarios:
        print(list_scenarios())
        return
    if args.list_layouts:
        print(list_layouts())
        return

    if args.in_3d:
        play_in_3d(args)
        return

    from game import Game

    scenario = SCENARIOS_BY_NAME[args.scenario] if args.scenario else None
    layout = LAYOUTS_BY_NAME[args.layout] if args.layout else None
    Game(
        debug=args.debug,
        seed=args.seed,
        speed=args.speed,
        scenario=scenario,
        layout=layout,
        big_map=args.map,
    ).run()


if __name__ == "__main__":
    main()
