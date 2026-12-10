"""R1d-3a: NPCs with a person's body (in the layout prototypes only).

The body lies along the axis the NPC last walked (as the player's lies
along the way they face), turns about its centre unless that would put it
into a wall or someone, and is what doors, collisions and ways round see.
"""

from collections import defaultdict

import pygame
import pytest

from body_shape import BODY_TURN_MARGIN_DEG
from collision import Bodies
from layout_prototypes import BODIES, LAYOUTS, LAYOUTS_BY_NAME
from npc import FemaleNormalStudent, MaleNormalStudent
from npc_walker import NPCWalker
from map_renderer import MapRenderer
from scenes import SceneManager
from stall_manager import StallManager

PLACE = "test"
NPC_TYPES = {"male": MaleNormalStudent, "female": FemaleNormalStudent}


def _npc(gender: str = "male", at=(100.0, 100.0), body=True):
    npc = NPC_TYPES[gender](f"{gender}-{at}", gender)
    npc.place(PLACE, at)
    if body:
        npc.set_body(BODIES[gender])
    return npc


def _square(at) -> MaleNormalStudent:
    return _npc("male", at, body=False)


@pytest.mark.parametrize("gender", ["male", "female"])
def test_an_npc_is_a_square_unless_given_a_persons_body(gender) -> None:
    npc = _npc(gender, body=False)
    assert npc.rect.size == (24, 24)
    across, depth = BODIES[gender]
    npc.set_body(BODIES[gender])
    assert npc.rect.size == (across, depth)
    assert npc.rect.center == (100, 100)
    npc.set_body(None)
    assert npc.rect.size == (24, 24)


@pytest.mark.parametrize("gender", ["male", "female"])
def test_the_body_turns_to_the_way_it_walks_about_its_centre(gender) -> None:
    npc = _npc(gender)
    walker = NPCWalker(npc)
    across, depth = BODIES[gender]
    for target, size in (
        ((200.0, 100.0), (depth, across)),
        ((200.0, 200.0), (across, depth)),
        ((100.0, 200.0), (depth, across)),
        ((100.0, 100.0), (across, depth)),
    ):
        for _ in range(120):
            if walker.walk_to(target, 1 / 60):
                break
        assert npc.position == pygame.Vector2(target)
        assert npc.rect.size == size, target
        assert abs(npc.rect.centerx - npc.position.x) <= 1
        assert abs(npc.rect.centery - npc.position.y) <= 1


def test_the_body_does_not_flip_back_and_forth_near_a_diagonal() -> None:
    npc = _npc()
    across, depth = BODIES["male"]
    fits = lambda rect: True  # noqa: E731
    past = pygame.Vector2(1, 0).rotate(-(45 + BODY_TURN_MARGIN_DEG / 2))
    npc.turn_body((past.x, past.y), fits)
    assert npc.rect.size == (across, depth)  # still lying across the way up
    npc.turn_body((1.0, 0.0), fits)
    assert npc.rect.size == (depth, across)
    npc.turn_body((past.x, past.y), fits)
    assert npc.rect.size == (depth, across)


def test_the_body_does_not_turn_into_someone_and_turns_once_clear() -> None:
    mover = _npc()
    across, depth = BODIES["male"]
    # Just below: clear of the body as it lies (across the way), in it once
    # turned to walk right.
    other = _square((100.0, 122.0))
    bodies = Bodies([mover, other])
    walker = NPCWalker(mover)
    walker.walk_to((400.0, 100.0), 0.05, bodies)
    assert mover.position.x > 100
    assert mover.rect.size == (across, depth)
    other.place(PLACE, (100.0, 300.0))
    walker.walk_to((400.0, 100.0), 0.05, bodies)
    assert mover.rect.size == (depth, across)


def test_someone_beside_a_turned_body_is_in_its_way_by_both_shapes() -> None:
    """Walking right, a body lies 25 px tall: someone 20 px below its line,
    lying the same way, is in its way (a square's width, 13 px, would say
    not)."""
    mover = _npc()
    mover.face((1.0, 0.0))
    other = _npc(at=(140.0, 120.0))
    other.face((1.0, 0.0))
    found = Bodies([mover, other]).ahead(mover, pygame.Vector2(1, 0), 100)
    assert found is not None and found[0] is other


def test_a_way_is_clear_only_if_the_body_fits_turned_to_walk_it() -> None:
    """Lying across (it last walked right), the body is 13 px wide; walking
    up between two people 26 px apart it is 25 px wide and does not fit."""
    mover = _npc()
    mover.face((1.0, 0.0))
    left, right = _square((75.0, 60.0)), _square((125.0, 60.0))
    bodies = Bodies([mover, left, right])
    up = [pygame.Vector2(100, 100), pygame.Vector2(100, 30)]
    assert not bodies.path_clear(mover, up)
    right.place(PLACE, (140.0, 60.0))
    assert bodies.path_clear(mover, up)


def _shuts_on(stall, rect: pygame.Rect) -> bool:
    stall.door.snap_open()
    stall.door.request_close()
    for _ in range(240):
        stall.door.update(1 / 60, obstacles=[rect])
    return stall.door.is_fully_closed


@pytest.mark.parametrize("gender", ["male", "female"])
@pytest.mark.parametrize("layout", LAYOUTS, ids=[layout.name for layout in LAYOUTS])
def test_the_door_shuts_on_an_npc_at_the_toilet(layout, gender) -> None:
    """An NPC using a prototype stall stands at its use point facing the
    door: the door shuts all the way in front of it."""
    stalls = StallManager.from_map_data(layout.map).stalls
    for config in layout.map.stalls:
        npc = _npc(gender, at=config.npc_use_point)
        npc.face(config.inward_direction)
        assert _shuts_on(stalls[config.stall_id], npc.rect), config.stall_id


def test_a_square_npc_at_the_toilet_would_keep_the_door_open() -> None:
    """Why NPCs need a person's body there (V5's stalls are only as deep as
    a person needs)."""
    layout = LAYOUTS_BY_NAME["V5"]
    stalls = StallManager.from_map_data(layout.map).stalls
    config = layout.map.stalls[0]
    npc = _square(config.npc_use_point)
    assert not _shuts_on(stalls[config.stall_id], npc.rect)


def test_npcs_in_the_real_game_stay_squares() -> None:
    pygame.font.init()
    manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=1)
    manager.start_game("male")
    keys = defaultdict(bool)  # no key held
    for _ in range(600):
        manager.update(1 / 60, keys)
    npcs = [npc for traffic in manager.traffic.values() for npc in traffic.npcs]
    assert npcs
    assert all(npc.body is None and npc.rect.size == (24, 24) for npc in npcs)
