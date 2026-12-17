"""M5-2c-1.1: two jams in the hallway, found comparing M5-2c-1 with the version
before it (seeds 13 and 14)."""

import os
from collections import defaultdict

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

import restroom_choice  # noqa: E402
from restroom_choice import ChoiceSettings  # noqa: E402

from scenes import SceneManager  # noqa: E402
from tests.test_classroom_ways import FRAME, _NoKeys  # noqa: E402


def _stuck_and_passes(seed: float, seconds: float) -> tuple[int, int, int]:
    pygame.init()
    manager = SceneManager(npc_traffic=True, rng_seed=seed)
    manager.urgency_frozen = True
    manager.start_game("male")
    held: dict = defaultdict(float)
    stuck = walls = 0
    for _ in range(round(seconds / FRAME)):
        manager.update(FRAME, _NoKeys())
        for traffic in manager.school.traffic.values():
            for trip in traffic.trips:
                blocked = trip.walker.blocked_s
                stuck += blocked > 5 >= held[trip]
                held[trip] = blocked
                walls = max(walls, trip.walker.wall_stops)
    return stuck, sum(traffic.pass_throughs for traffic in manager.school.traffic.values()), walls


def test_one_stepped_aside_in_a_restroom_doorway_on_the_way_to_another_floor_gets_out_of_it() -> None:
    """Seed 13: at 37 s someone off to 3F gives way at 1F's men's exit and
    ends up beside it; straight out from there is into the door frame."""
    stuck, passes, walls = _stuck_and_passes(13, 50)
    assert stuck == 0 and passes == 0 and walls < 50


def test_two_each_in_the_others_way_do_not_wait_for_each_other_as_in_a_line(monkeypatch) -> None:
    """Seed 14: at 126 s one off to 2F (its restroom's door at the same
    point of the map as 1F women's) and one to 1F women's step out of class
    1-6, each into the other's way; each took the other for the last of a
    line to that door, and neither went on (with 11 more behind them).
    (M5-2c-2: as in M5-2c-1, one moving on once at most.)"""
    monkeypatch.setattr(restroom_choice, "SETTINGS", ChoiceSettings(max_moves=1))
    stuck, passes, _ = _stuck_and_passes(14, 140)
    assert stuck == 0 and 0 < passes <= 2
