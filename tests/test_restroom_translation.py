"""R1d-2b: a restroom's map moved anywhere: every place on it moves, the
rest stays. (RF-3a: that a moved restroom runs its NPCs the same is V5's,
test_tail_join_traffic.)
"""

import pygame
import pytest

from map_data import HALLWAY_MAPS, RESTROOM_MAPS, MapData, StallConfig

# Even, so a moved coordinate rounds the same way (``round`` keeps halves
# even).
OFFSET = (1000, 700)


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.init()


# --- What moves ----------------------------------------------------------------

# Fields that are places on the map (moved), and those that are not:
# directions, sizes, names, and places on another map (a door's ``spawn``,
# a stair's ``arrival``).
MOVED_MAP_FIELDS = {
    "walkable_bounds",
    "walls",
    "fixtures",
    "doors",
    "spawn",
    "stalls",
    "stairs",
    "partitions",
    "npc_layout",
    "sky", "scenery", "steps",  # M1b, M2a
}
KEPT_MAP_FIELDS = {"name", "background", "gender", "ceiling_height", "open_sky"}  # M1b: a height; M2b
MOVED_STALL_FIELDS = {
    "door_rect",
    "interaction_point",
    "hinge_position",
    "inside_interaction_point",
    "interior_rect",
    "toilet_rect",
    "npc_use_point",
    "queue",
}
KEPT_STALL_FIELDS = {
    "stall_id",
    "restroom_id",
    "interaction_radius",
    "hinge_side",
    "inward_direction",
}


def _fields(cls) -> set[str]:
    return set(cls.__dataclass_fields__)


def test_every_field_is_either_moved_or_kept_on_purpose() -> None:
    """A new field must be added to one of the lists above (and moved in
    ``translated`` if it is a place)."""
    assert MOVED_MAP_FIELDS | KEPT_MAP_FIELDS == _fields(MapData)
    assert MOVED_STALL_FIELDS | KEPT_STALL_FIELDS == _fields(StallConfig)


@pytest.mark.parametrize("map_id", ["mens", "womens", "mens-3F"])
def test_translated_moves_the_places_and_keeps_the_rest(map_id) -> None:
    dx, dy = OFFSET
    original = RESTROOM_MAPS[map_id]
    moved = original.translated(dx, dy)
    for name in KEPT_MAP_FIELDS:
        assert getattr(moved, name) == getattr(original, name)
    x, y, width, height = original.walkable_bounds
    assert moved.walkable_bounds == (x + dx, y + dy, width, height)
    assert moved.spawn == (original.spawn[0] + dx, original.spawn[1] + dy)
    for wall, moved_wall in zip(
        (*original.walls, *original.partitions), (*moved.walls, *moved.partitions)
    ):
        assert moved_wall == (wall[0] + dx, wall[1] + dy, wall[2], wall[3])
    for fixture, moved_fixture in zip(original.fixtures, moved.fixtures):
        assert moved_fixture.rect[:2] == (fixture.rect[0] + dx, fixture.rect[1] + dy)
    for door, moved_door in zip(original.doors, moved.doors):
        assert moved_door.rect[:2] == (door.rect[0] + dx, door.rect[1] + dy)
        assert moved_door.spawn == door.spawn
    assert moved.npc_layout == original.npc_layout.translated(dx, dy)
    for stall, moved_stall in zip(original.stalls, moved.stalls):
        for name in KEPT_STALL_FIELDS:
            assert getattr(moved_stall, name) == getattr(stall, name)
        px, py = stall.interaction_point
        assert moved_stall.interaction_point == (px + dx, py + dy)
        assert moved_stall.queue == stall.queue.translated(dx, dy)
        for name in ("door_rect", "interior_rect", "toilet_rect"):
            rect, moved_rect = getattr(stall, name), getattr(moved_stall, name)
            assert moved_rect == (rect[0] + dx, rect[1] + dy, rect[2], rect[3])
        for name in ("hinge_position", "inside_interaction_point", "npc_use_point"):
            point, moved_point = getattr(stall, name), getattr(moved_stall, name)
            if point is None:
                assert moved_point is None
            else:
                assert moved_point == (point[0] + dx, point[1] + dy)


def test_translated_keeps_where_the_stairs_take_you() -> None:
    hallway = HALLWAY_MAPS[2]
    moved = hallway.translated(*OFFSET)
    assert hallway.stairs
    for stair, moved_stair in zip(hallway.stairs, moved.stairs):
        assert moved_stair.arrival == stair.arrival
        assert moved_stair.rect[:2] == (stair.rect[0] + OFFSET[0], stair.rect[1] + OFFSET[1])
