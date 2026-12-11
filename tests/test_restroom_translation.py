"""R1d-2b: a restroom moved anywhere on the map runs its NPCs the same.

The NPC traffic reads all of a restroom's geometry from its layout objects
(``map.npc_layout``, ``stall.queue_line``), never from fixed numbers, so the
game can become one big map: a restroom moved by any offset must give the
same stall choices, the same phases in the same order and the same moves,
shifted by that offset (to well within a hundredth of a pixel: moved
coordinates round a little differently).
"""

from dataclasses import replace
from random import Random

import pygame
import pytest

from collision import Bodies
from game_map import GameMap
from map_data import (
    HALLWAY_MAPS,
    RESTROOM_MAPS,
    MapData,
    StallConfig,
    floor_of,
    hallway_id,
)
from restroom_layout import RestroomLayout
from restroom_traffic import RestroomTraffic
from scenes import update_stall_doors
from stall_manager import StallManager
from traffic_settings import traffic_settings

# Even, so a moved coordinate rounds the same way (``round`` keeps halves
# even).
OFFSET = (1000, 700)
TOLERANCE = 0.01


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.init()


def _run(
    restroom_id: str,
    offset: tuple[int, int],
    seed: int,
    seconds: float,
    *,
    player_at=None,
    sent_out_from=(),
):
    """Frames of the restroom's traffic, moved by ``offset``: each NPC's
    name, place, phase, stall, place in line and position (moved back)."""
    dx, dy = offset
    restroom_map = RESTROOM_MAPS[restroom_id].translated(dx, dy)
    manager = StallManager.from_map_data(restroom_map)
    traffic = RestroomTraffic(
        manager,
        Random(seed),
        traffic_settings(restroom_id),
        layout=restroom_map.npc_layout,
    )
    traffic.populate_initial()
    for x, y in sent_out_from:
        traffic.send_out_from((x + dx, y + dy))
    game_map = GameMap(restroom_map, manager)
    floor = floor_of(restroom_id)
    maps = {restroom_id: game_map, hallway_id(floor): GameMap(HALLWAY_MAPS[floor])}
    player = None
    if player_at is not None:
        player = pygame.Rect(0, 0, 24, 24)
        player.center = (player_at[0] + dx, player_at[1] + dy)
    frames = []
    for _ in range(round(seconds * 60)):
        walkers = {trip.npc: trip.walker for trip in traffic.trips}
        bodies = Bodies(
            walkers.keys(),
            restroom_id if player is not None else None,
            (lambda: player) if player is not None else None,
            walkers.get,
            maps,
        )
        traffic.update(1 / 60, bodies=bodies)
        update_stall_doors(
            game_map,
            1 / 60,
            (traffic.restroom_rects(), traffic.doors_held_open()),
            (player,) if player is not None else (),
        )
        frame = []
        for trip in traffic.trips:
            npc = trip.npc
            x, y = npc.position
            if npc.location == restroom_id:
                x, y = x - dx, y - dy
            queue = trip.queue
            frame.append(
                (
                    npc.name,
                    npc.location,
                    trip.phase,
                    None if trip.stall is None else trip.stall.stall_id,
                    None if queue is None else queue.position_of(npc),
                    (x, y),
                )
            )
        frames.append(frame)
    return frames, traffic.pass_throughs


def _assert_same(moved, original) -> None:
    moved_frames, moved_passes = moved
    frames, passes = original
    assert moved_passes == passes
    assert len(moved_frames) == len(frames)
    for number, (moved_frame, frame) in enumerate(zip(moved_frames, frames)):
        assert [entry[:5] for entry in moved_frame] == [
            entry[:5] for entry in frame
        ], f"frame {number}"
        for moved_entry, entry in zip(moved_frame, frame):
            (mx, my), (x, y) = moved_entry[5], entry[5]
            assert abs(mx - x) <= TOLERANCE and abs(my - y) <= TOLERANCE, (
                f"frame {number}: {entry[0]} at {(mx, my)}, not {(x, y)}"
            )


@pytest.mark.parametrize(
    ("restroom_id", "seed"),
    [("mens", 1), ("mens", 3), ("womens", 1), ("mens-3F", 2)],
)
def test_a_moved_restroom_runs_its_npcs_the_same(restroom_id, seed) -> None:
    _assert_same(
        _run(restroom_id, OFFSET, seed, 120),
        _run(restroom_id, (0, 0), seed, 120),
    )


def test_a_moved_restroom_runs_the_same_round_the_player_and_out_by_the_sinks() -> None:
    """The player stands at a stall door (the line waits for them, people
    coming down the lane get round them); someone leaves from by the sinks,
    left of the lanes (straight out)."""
    setup = {"player_at": (430, 277), "sent_out_from": [(250, 400), (300, 200)]}
    _assert_same(
        _run("mens", OFFSET, 2, 90, **setup),
        _run("mens", (0, 0), 2, 90, **setup),
    )


def test_a_restroom_not_wholly_moved_shows_up(monkeypatch) -> None:
    """The check above catches a restroom that is not wholly moved: with
    the NPCs' way in left where it was, the moved run differs."""
    original = _run("mens", (0, 0), 1, 30)
    moved_layout = RestroomLayout.translated

    def entry_left_behind(self, dx, dy):
        return replace(moved_layout(self, dx, dy), entry=self.entry)

    monkeypatch.setattr(RestroomLayout, "translated", entry_left_behind)
    with pytest.raises(AssertionError):
        _assert_same(_run("mens", OFFSET, 1, 30), original)


def _rethought_exit(offset, point):
    """Where an NPC held up at ``point`` on its way out of the men's room
    (heading for the foot of the down lane) goes instead (07B-3a.2: only
    below the rows), moved back by ``offset``."""
    dx, dy = offset
    restroom_map = RESTROOM_MAPS["mens"].translated(dx, dy)
    manager = StallManager.from_map_data(restroom_map)
    traffic = RestroomTraffic(
        manager,
        Random(1),
        traffic_settings("mens"),
        layout=restroom_map.npc_layout,
    )
    trip = traffic.send_out_from((point[0] + dx, point[1] + dy))
    trip.waypoints = [restroom_map.npc_layout.exit]
    trip.walker.blocked_s = 10.0
    walkers = {trip.npc: trip.walker}
    traffic._bodies = Bodies(
        walkers.keys(), None, None, walkers.get, {"mens": GameMap(restroom_map, manager)}
    )
    traffic._rethink_exit(trip)
    return [(x - dx, y - dy) for x, y in trip.waypoints]


@pytest.mark.parametrize("point", [(300, 300), (330, 420), (330, 460), (300, 495)])
def test_a_moved_restroom_rethinks_the_way_out_the_same(point) -> None:
    """Held up on the way out: above the rows it keeps its way, below them
    it takes another point of the exit; the same in a moved restroom."""
    assert _rethought_exit(OFFSET, point) == _rethought_exit((0, 0), point)


def test_the_way_out_is_rethought_only_below_the_rows() -> None:
    exit_point = RESTROOM_MAPS["mens"].npc_layout.exit
    assert _rethought_exit((0, 0), (300, 300)) == [exit_point]
    assert _rethought_exit((0, 0), (300, 495)) != [exit_point]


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
    "lifted",  # M2b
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
