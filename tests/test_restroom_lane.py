"""Tasks 06C-2 and 06C-3: busy restrooms keep moving and nobody overlaps
(RF-3a: the old restroom V0's lanes, rows and ways round a line are gone;
V5's are test_restroom_traffic's)."""

import itertools

import pygame
import pytest

from npc_trip import TripPhase
from npc_walker import held_up_by_player
from scenes import SceneManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


def _overlaps(npcs) -> list:
    return [
        (a, b)
        for a, b in itertools.combinations(npcs, 2)
        if a.location is not None
        and a.location == b.location
        and a.rect.colliderect(b.rect)
    ]


def _keys() -> dict[int, bool]:
    return {
        key: False
        for key in (
            pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s,
            pygame.K_LSHIFT, pygame.K_RSHIFT,
        )
    }


@pytest.mark.parametrize(
    ("seed", "where"),
    [
        (0, None),
        (1, None),
        (2, None),
        # RF-2b: on the big map (the V0 restrooms' cases, the player in their
        # lanes, are gone with them).
        (2, ("hallway", (1700, 540))),
    ],
)
def test_busy_restrooms_keep_moving_and_nobody_overlaps(seed, where) -> None:
    manager = SceneManager(npc_traffic=True, rng_seed=seed)
    manager.going_out = False  # (M5-3c: the restrooms' traffic, as it was)
    manager.start_game("male")
    if where is None:
        manager.player.position.update(1500, 650)
    else:
        _, (x, y) = where
        manager.player.position.update(x - 12, y - 12)

    overlapping_frames = 0
    finished = set()
    for _ in range(120 * 60):
        manager.urgency.base_urgency = 0
        manager.update(1 / 60, _keys())
        npcs = [npc for npc in manager.school.all_npcs() if npc.location is not None]
        if _overlaps(npcs):
            overlapping_frames += 1
        bodies = manager.bodies()
        for traffic in manager.school.traffic.values():
            for trip in traffic.trips:
                if trip.phase is TripPhase.TO_CLASSROOM:
                    finished.add(trip)
                # Nobody is stuck on other NPCs for long, except behind
                # someone the player holds up (07A-2.1): they wait too.
                if (
                    trip.walker.blocked_by is not None
                    and not held_up_by_player(trip.walker.blocked_by, bodies)
                ):
                    assert trip.walker.blocked_s < 5, (trip.phase, trip.npc.position)

    assert len(finished) >= 6
    assert overlapping_frames <= 30
    assert sum(traffic.pass_throughs for traffic in manager.school.traffic.values()) <= 2
