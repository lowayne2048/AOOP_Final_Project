"""M1c-4: a restroom's look (restroom3d): where the things in the way are."""

import math
import os
import random

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from panda3d.core import LightAttrib, NodePath  # noqa: E402

from floor_plan import CEILING, MAP_FLOORS, floor_plan  # noqa: E402
from frontend3d import restroom3d  # noqa: E402
from frontend3d.building3d import build_building  # noqa: E402
from frontend3d.restroom3d import DOORS, REPLACED, Restroom, StallDoorView, kind_of, restroom_of  # noqa: E402
from frontend3d.shapes3d import NO_SHADOW  # noqa: E402
from frontend3d.world3d import floor_height, to_world  # noqa: E402
from map_data import FLOORS, FP_FIXTURE_HEIGHTS, HOME_FLOOR  # noqa: E402
from stall import Availability, LockState, Stall  # noqa: E402

PLAN = floor_plan(HOME_FLOOR)  # the men's on the left
OTHER = floor_plan(1)  # the men's on the right (its urinals on the other wall)


@pytest.fixture(scope="module")
def rooms():
    return [Restroom.of(PLAN, 0), Restroom.of(PLAN, 1), Restroom.of(OTHER, 1)]


def _on_map(mesh) -> list:
    return [(x * 50, -y * 50, z * 50 - mesh.base) for (x, y, z), _, _ in mesh.rows]


def _alone(plan, index: int, thing) -> list:
    """What is drawn for one fixture."""
    room = Restroom.of(plan, index)
    for mesh in (room.solid, room.shine):
        mesh.rows.clear()
        mesh.triangles.clear()
    if thing.kind == "sink":
        room._sink(thing.rect)
    else:
        restroom3d._THINGS[thing.kind](room, thing)
    return _on_map(room.solid) + _on_map(room.shine)


@pytest.mark.parametrize("plan, index", [(PLAN, 0), (PLAN, 1), (OTHER, 0), (OTHER, 1)])
def test_things_stand_where_they_are_in_the_way(plan, index) -> None:
    seen = {}
    for thing in plan.map.fixtures:
        if restroom_of(plan, thing.rect) == index and (thing.kind in restroom3d._THINGS or thing.kind == "sink"):
            seen.setdefault(thing.kind, thing)
    assert len(seen) == (9 if Restroom.of(plan, index).kind == "mens" else 5)
    for kind, thing in seen.items():
        (x, y, width, depth), points = thing.rect, _alone(plan, index, thing)
        xs, ys, heights = zip(*points)
        beside = 1.5
        assert x - beside <= min(xs) and max(xs) <= x + width + beside, kind
        assert y - beside <= min(ys) and max(ys) <= y + depth + beside, kind
        # All of its length and depth, not less, whichever wall it is on.
        if kind != "partition_foot":
            assert min(xs) <= x + 1.2 and max(xs) >= x + width - 1.2, kind
            assert min(ys) <= y + 1.2 and max(ys) >= y + depth - 1.2, kind
        low, high = FP_FIXTURE_HEIGHTS[kind]
        over = {"stall": 22, "sink": 8, "urinal": 14, "urinal_accessible": 14}.get(kind, 2)
        under = {"sink": 22, "rail": 1.5}.get(kind, 0.01)  # its waste pipe; its plates
        assert low - under <= min(heights) and high - 6 <= max(heights) <= high + over, kind


def test_everything_is_in_the_room_under_the_hung_ceiling(rooms) -> None:
    for room in rooms:
        x, y, width, depth = room.room
        for mesh in (room.solid, room.tiles, room.floor, room.overhead, room.glow, room.shine, room.glass):
            for px, py, height in _on_map(mesh):
                assert x - 3 <= px <= x + width + 3  # (a board's foot by the wall: into it)
                assert y - 14 <= py <= y + depth + 14.1  # the windows, the entrance's head
                assert -0.01 <= height <= CEILING
                assert height <= restroom3d.HUNG or py >= y + depth - 0.01  # (the head is the hallway's wall)


def test_every_shape_faces_out() -> None:
    # A box's and an oval's faces from their middle: their volume is positive.
    for kind in ("stall", "urinal", "urinal_screen", "rail", "partition_foot"):
        thing = next(f for f in PLAN.map.fixtures if f.kind == kind and restroom_of(PLAN, f.rect) == 0)
        room = Restroom.of(PLAN, 0)
        room.solid.rows.clear()
        room.solid.triangles.clear()
        restroom3d._THINGS[kind](room, thing)
        rows, volume = room.solid.rows, 0.0
        origin = rows[0][0]
        for corners in room.solid.triangles:
            a, b, c = ([p - o for p, o in zip(rows[i][0], origin)] for i in corners)
            volume += (a[0] * (b[1] * c[2] - b[2] * c[1]) + a[1] * (b[2] * c[0] - b[0] * c[2]) + a[2] * (b[0] * c[1] - b[1] * c[0]))
        assert volume > 0, kind


def test_normals_are_square_to_their_faces(rooms) -> None:
    for room in rooms:
        for mesh in (room.solid, room.tiles, room.floor, room.overhead, room.glow, room.shine):
            for corners in mesh.triangles:
                (a, normal, _), (b, _, _), (c, _, _) = (mesh.rows[i] for i in corners)
                u, v = [q - p for p, q in zip(a, b)], [q - p for p, q in zip(a, c)]
                face = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
                size = math.hypot(*face)
                if size > 1e-6:
                    assert sum(f * n for f, n in zip(face, normal)) > 0.95 * size


def test_the_tiles_go_round_the_room_up_to_the_windows_and_face_in(rooms) -> None:
    for room in rooms:
        x, y, width, depth = room.room
        assert max(p[2] for p in _on_map(room.tiles)) == pytest.approx(restroom3d.TILED)
        assert restroom3d.TILED < restroom3d.WINDOW[0]
        sides = set()
        for (px, py, _), (_, normal, _) in zip(_on_map(room.tiles), room.tiles.rows):
            for side, near, towards in (
                ("west", abs(px - x) < 1, normal[0]), ("east", abs(px - x - width) < 1, -normal[0]),
                ("north", abs(py - y) < 1, -normal[1]), ("south", abs(py - y - depth) < 1, normal[1]),
            ):
                # (In front of the wall, or the wall would hide them.)
                if near and abs(towards) > 0.9:
                    out = {"west": px - x, "east": x + width - px, "north": py - y, "south": y + depth - py}[side]
                    assert out > 0.3, side
                    assert towards > 0, side  # into the room
                    sides.add(side)
        assert sides == {"west", "east", "north", "south"}
        # None over the way in.
        gap = room.entrance
        assert gap[1] - gap[0] == 60
        corners = _on_map(room.tiles)
        for first in range(0, len(corners), 4):
            face = corners[first : first + 4]
            if all(abs(p[1] - y - depth) < 1 for p in face):
                assert max(p[0] for p in face) <= gap[0] or min(p[0] for p in face) >= gap[1]


def test_a_rail_runs_over_every_door(rooms) -> None:
    # The user: joined over the doors (as a school's are).
    for room in rooms:
        low, high = restroom3d.RAIL
        rows = [room.solid.rows[i : i + 4] for i in range(0, len(room.solid.rows), 4)]
        points = _on_map(room.solid)
        top = [p for p, row in zip(points, room.solid.rows) if abs(p[2] - high) < 0.01 and row[2] == restroom3d.BOARD_EDGE]
        assert rows and top
        for stall in room.stalls:
            x, y, width, depth = stall.door_rect
            assert min(p[0] for p in top) < x and max(p[0] for p in top) > x + width
        assert low > restroom3d.DOOR_HEIGHTS[1]


def test_the_men_and_the_women_have_doors_of_their_own_color(rooms) -> None:
    assert DOORS["mens"] != DOORS["womens"]
    assert [room.kind for room in rooms] == ["mens", "womens", "mens"]
    for room in rooms:  # the closet's door, as the stalls'
        colors = {row[2] for row in room.solid.rows}
        assert DOORS[room.kind] in colors
        assert not (set(DOORS.values()) - {DOORS[room.kind]}) & colors


class _Stall:
    def __init__(self, config) -> None:
        from stall_door import StallDoor

        self.door = StallDoor(config.door_rect, hinge_side=config.hinge_side, inward_direction=config.inward_direction)
        self.lock_state = LockState.UNLOCKED
        # B3-2: as a stall in use (no toilet drawn here).
        self.stall_id = config.stall_id
        self.toilet_rect = None
        self.availability = Availability.AVAILABLE
        self.clogged = False


@pytest.mark.parametrize("plan, index", [(PLAN, 0), (PLAN, 1)])
def test_the_bolt_is_inside_and_slides_across_when_locked(plan, index) -> None:
    for config in Restroom.of(plan, index).stalls:
        stall = _Stall(config)
        view = StallDoorView(NodePath("doors"), stall, 0.0, kind_of(config.stall_id))
        x, y, width, depth = config.door_rect
        low, high = view.bolt.getTightBounds(view.node.getParent())
        assert -high.y * 50 < y + depth / 2 and -low.y * 50 < y + depth / 2  # the stall is up the map
        assert x < low.x * 50 and high.x * 50 < x + width
        stall.lock_state = LockState.LOCKED
        view.sync()
        low, high = view.bolt.getTightBounds(view.node.getParent())
        if config.hinge_side == "start":
            assert high.x * 50 > x + width + 1
        else:
            assert low.x * 50 < x - 1
        # Nothing outside moves or changes with it.
        assert -low.y * 50 < y + depth / 2


@pytest.mark.parametrize("plan, index", [(PLAN, 0), (PLAN, 1), (OTHER, 1)])
def test_a_stall_out_of_order_has_a_notice_outside_and_a_clogged_one_a_poop_in_its_toilet(plan, index) -> None:
    """B3-2: shown while they are so (stall_events)."""
    for config in Restroom.of(plan, index).stalls:
        stall = Stall(config)
        doors = NodePath("doors")
        view = StallDoorView(doors, stall, 0.0, kind_of(config.stall_id))
        assert view.notice.isHidden() and view.poop.isHidden()
        stall.set_availability(Availability.OUT_OF_ORDER)
        view.sync()
        assert not view.notice.isHidden() and view.poop.isHidden()
        # On the door, outside (the aisle side).
        x, y, width, depth = config.door_rect
        low, high = view.notice.getTightBounds(doors)
        assert x < low.x * 50 and high.x * 50 < x + width
        assert -high.y * 50 > y + depth / 2 - 0.1  # (map y down)
        stall.set_availability(Availability.AVAILABLE)
        stall.clog()
        view.sync()
        assert view.notice.isHidden() and not view.poop.isHidden()
        # In the toilet's bowl, over the seat.
        tx, ty, tw, td = config.toilet_rect
        low, high = view.poop.getTightBounds(doors)
        assert tx <= low.x * 50 and high.x * 50 <= tx + tw
        assert ty <= -high.y * 50 and -low.y * 50 <= ty + td
        assert high.z * 50 > FP_FIXTURE_HEIGHTS["stall"][1]


def test_the_ceiling_is_hung_with_light_panels_and_casts_no_shadow(rooms) -> None:
    for room in rooms:
        assert len(room.lamps) >= 6
        assert {round(p[2], 2) for p in _on_map(room.glow)} == {restroom3d.HUNG - 0.5}
        assert all(row[1] == pytest.approx((0, 0, -1)) for row in room.glow.rows + room.overhead.rows)
        lamps = room.node.find("overhead")
        assert lamps.isHidden(NO_SHADOW)
        assert lamps.find("light panels").getAttrib(LightAttrib).hasAllOff()


def test_the_building_has_the_restrooms_in_place_of_their_boxes() -> None:
    before = random.getstate()
    scene = build_building()
    assert random.getstate() == before
    assert scene.root.findAllMatches("**/restroom *-*").getNumPaths() == 2 * len(FLOORS)
    plans = {floor: floor_plan(floor) for floor in MAP_FLOORS}
    for box in scene.boxes:
        if box.floor in plans and box.kind in REPLACED:
            assert restroom_of(plans[box.floor], box.rect) is None, box
    assert [b for b in scene.boxes if b.kind == "screen_wall"] and [b for b in scene.boxes if b.kind == "vent_sill"]


def test_the_big_maps_doors_are_the_restrooms_own() -> None:
    from frontend3d.game3d import new_game
    from frontend3d.view3d import View3D

    view = View3D(NodePath("render"), NodePath("camera"), new_game(7, "male"))
    view.sync()
    doors = view.scene.doors
    assert len(doors) == 24 and all(isinstance(door, StallDoorView) for door in doors.values())
    for name, door in doors.items():
        assert door.color == DOORS["mens" if ":mens" in name else "womens"]
        floor = int(name.split(":")[0])
        x, y, width, depth = door.stall.config.door_rect if hasattr(door.stall, "config") else (None,) * 4
        assert door.node.getZ() * 50 == pytest.approx(floor_height(floor))
        if x is not None:
            assert door.node.getX() == pytest.approx(to_world(x + width / 2, y, 0)[0])
