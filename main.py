"""Start the game. ``--help`` lists the developer options (07T-2a, 07T-2b)."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from debug_tools import SPEEDS
from layout_prototypes import LAYOUTS_BY_NAME, list_layouts
from scenarios import SCENARIOS, SCENARIOS_BY_NAME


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
        help="R1d: start in a candidate men's restroom layout (no NPCs in it, "
        "first person; turns on --debug); see --list-layouts",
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
        "one map, first person, no NPCs yet; turns on --debug); male or female",
    )
    args = parser.parse_args(argv)
    starts = [name for name in ("layout", "scenario", "map") if getattr(args, name) is not None]
    if len(starts) > 1:
        parser.error(f"--{starts[0]} and --{starts[1]} cannot be used together")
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


def main(argv: Sequence[str] | None = None) -> None:
    args = parse_args(argv)
    if args.list_scenarios:
        print(list_scenarios())
        return
    if args.list_layouts:
        print(list_layouts())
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
