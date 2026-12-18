"""M1c-6c: the campus's buildings (campus_plan.BUILDINGS) from outside:
nobody goes in (the user: only the home building is walked in), and no
building says what it is for.

A building is a block: its walls up to its roof's parapet, a band at each
floor and round its foot; on its faces, a little in front of them (the
layer drawn over the walls: setDepthOffset), the windows, or an open
hallway: its shade over the parapet with the columns across it. As the
home building, a building's hallway faces the courtyard (the courtyard
group) or the south; the other long side has the windows. Over the
administration building's middle the clock tower, a floor higher, a clock
on both its faces and the passage through its ground floor. The halls have
an arched roof, the sheds a roof on posts. On a block of three floors or
more, the stairs' head on the roof with a water tank on it, as on most
schools in Taiwan.
"""

from __future__ import annotations

from math import cos, pi, sin

from panda3d.core import NodePath

import campus_plan as cp
from frontend3d import colors3d
from frontend3d.campus3d import FOOT, campus_box, finish, world
from frontend3d.geometry import Mesh, Rgb

H = cp.FLOOR_HEIGHT
BAND = (0.3, 0.15)  # a floor's band: how high, how far out
FOOT_BAND = (0.6, 0.05)
OUT = 0.05  # what is on a face: this far in front of it
WINDOW = (2.2, 1.6, 0.9)  # wide, high, its sill over the floor
WINDOW_EVERY = 3.4
HALLWAY_PARAPET = 1.1
COLUMN_EVERY, COLUMN = 4.0, 0.45
EDGE = 1.5  # no window nearer a corner
CLOCK = (1.6, 2.0)  # its radius, its middle under the tower's top
STAIRS_HEAD = (6.0, 5.0, 3.0)  # along, across, high
TANK = (0.9, 1.6)  # radius, high
POSTS_EVERY, POST = 4.0, 0.16
SHED_ROOF = (0.12, 0.3)  # thick, overhang

SOUTH, NORTH, WEST, EAST = "south", "north", "west", "east"

# Each building: its palette and its sides (the others plain): an open
# hallway on one, windows on the rest of its long sides.
STYLES: dict[str, tuple[str, dict[str, str]]] = {
    "行政大樓": ("courtyard", {NORTH: "hallway", SOUTH: "windows"}),
    "鐘樓": ("courtyard", {}),
    "教學大樓（西）": ("courtyard", {EAST: "hallway", WEST: "windows"}),
    "教學大樓（東）": ("courtyard", {WEST: "hallway", EAST: "windows"}),
    "高中部教學大樓": ("courtyard", {SOUTH: "hallway", NORTH: "windows"}),
    "活動中心": ("brick", {}),
    "科學大樓": ("cream", {SOUTH: "hallway", NORTH: "windows", EAST: "windows", WEST: "windows"}),
    "藝能大樓": ("cream", {SOUTH: "hallway", NORTH: "windows", EAST: "windows", WEST: "windows"}),
    "福利社": ("cream", {SOUTH: "windows", EAST: "windows", WEST: "windows", NORTH: "windows"}),
    "回收場": ("hall", {}),
    "體育館": ("hall", {}),
    "社團大樓": ("cream", {SOUTH: "hallway", NORTH: "windows", EAST: "windows", WEST: "windows"}),
    "圖書館": ("brick", {SOUTH: "windows", NORTH: "windows", EAST: "windows", WEST: "windows"}),
    "專科教室大樓": ("cream", {SOUTH: "hallway", NORTH: "windows", EAST: "windows"}),
    "單車棚": ("hall", {}),
    "警衛室": ("cream", {SOUTH: "windows", EAST: "windows", WEST: "windows", NORTH: "windows"}),
}


class Parts:
    """The meshes the buildings are made of: walls and roofs (``body``),
    what is on the faces (``face``, drawn over the walls)."""

    def __init__(self) -> None:
        self.body = Mesh("campus_buildings")
        self.face = Mesh("campus_faces")


def building_parts(buildings=None) -> Parts:
    """``buildings``: some of campus_plan's (None: all)."""
    parts = Parts()
    towers = [b for b in cp.BUILDINGS if b.kind == "tower"]
    for building in cp.BUILDINGS if buildings is None else buildings:
        palette = colors3d.CAMPUS_PALETTES[STYLES[building.name][0]]
        if building.kind == "tower":
            _tower(parts, building, palette)
        elif building.kind == "hall":
            _hall(parts, building, palette)
        elif building.kind == "shed":
            _shed(parts, building)
        else:
            for index, rect in enumerate(building.parts):
                for piece in _around_towers(rect, towers):
                    _block(parts, piece, building.floors, palette, _sides(building, index, piece, rect))
    return parts


def build_buildings() -> NodePath:
    parts = building_parts()
    root = NodePath("campus_buildings")
    for mesh, layer in ((parts.body, 0), (parts.face, 1)):
        finish(mesh)
        root.attachNewNode(mesh.node()).setDepthOffset(layer)
    return root


def _around_towers(rect: cp.Rect, towers) -> list[cp.Rect]:
    """``rect`` without where a tower stands across it (the administration
    building in two, the tower between)."""
    for tower in towers:
        tx0, _, tx1, _ = tower.parts[0]
        if cp.overlap(tower.parts[0], rect):
            return [(rect[0], rect[1], tx0, rect[3]), (tx1, rect[1], rect[2], rect[3])]
    return [rect]


def _sides(building: cp.Building, index: int, piece: cp.Rect, whole: cp.Rect) -> dict[str, str]:
    """Its sides' kinds; an L's second part (index 1) turned: its hallway
    on its west side. A piece cut beside a tower has no face on that side."""
    sides = dict(STYLES[building.name][1])
    if index == 1:
        sides = {WEST: "hallway", EAST: "windows"}
    if piece[0] != whole[0]:
        sides.pop(WEST, None)
    if piece[2] != whole[2]:
        sides.pop(EAST, None)
    return sides


# --- a block ------------------------------------------------------------------


def _block(parts: Parts, rect: cp.Rect, floors: int, palette: dict[str, Rgb], sides: dict[str, str]) -> None:
    x0, y0, x1, y1 = rect
    top = floors * H + cp.ROOF_PARAPET
    campus_box(parts.body, (x0, y0, 0), (x1, y1, top), palette["wall"])
    _bands(parts.body, rect, floors, palette)
    for side, kind in sides.items():
        for floor in range(floors):
            if kind == "windows":
                _windows(parts.face, side, rect, floor * H, palette)
            else:
                _hallway(parts.face, side, rect, floor * H, palette)
    if floors >= 3:
        _stairs_head(parts.body, rect, top, palette)


def _bands(mesh: Mesh, rect: cp.Rect, floors: int, palette) -> None:
    x0, y0, x1, y1 = rect
    high, out = FOOT_BAND
    campus_box(mesh, (x0 - out, y0 - out, 0), (x1 + out, y1 + out, high), palette["foot"])
    high, out = BAND
    for floor in range(1, floors + 1):
        z = floor * H - high / 2
        campus_box(mesh, (x0 - out, y0 - out, z), (x1 + out, y1 + out, z + high), palette["band"])


def side_point(side: str, rect: cp.Rect, right: float, z: float, out: float = OUT):
    """A point on ``side`` of ``rect``, ``out`` in front of it, as one
    facing that side sees it: ``right`` along it to the right (the world's
    x on the south side, -x on the north, -y on the west, y on the east),
    ``z`` up."""
    x0, y0, x1, y1 = rect
    if side == SOUTH:
        return world(right, y0 - out, FOOT + z)
    if side == NORTH:
        return world(-right, y1 + out, FOOT + z)
    if side == WEST:
        return world(x0 - out, -right, FOOT + z)
    return world(x1 + out, right, FOOT + z)


NORMALS = {SOUTH: (0, -1, 0), NORTH: (0, 1, 0), WEST: (-1, 0, 0), EAST: (1, 0, 0)}


def to_right(side: str, along: float) -> float:
    """A place along ``side`` (x or y) as ``side_point``'s ``right``."""
    return along if side in (SOUTH, EAST) else -along


def on_side(mesh: Mesh, side: str, rect: cp.Rect, points, color: Rgb, out: float = OUT) -> None:
    """A flat shape on ``side``: ``points`` (right, up) counter-clockwise
    as seen from outside."""
    mesh.flat([side_point(side, rect, r, z, out) for r, z in points], color, NORMALS[side])


def face_quad(mesh: Mesh, side: str, rect: cp.Rect, a0: float, a1: float, z0: float, z1: float,
              color: Rgb, out: float = OUT) -> None:
    """A rectangle on ``side`` of ``rect``: from ``a0`` to ``a1`` along it
    (x on the south and north sides, y on the west and east), ``z0`` to
    ``z1`` up; facing out."""
    r0, r1 = sorted((to_right(side, a0), to_right(side, a1)))
    on_side(mesh, side, rect, [(r0, z0), (r1, z0), (r1, z1), (r0, z1)], color, out)


def _along(side: str, rect: cp.Rect) -> tuple[float, float]:
    return (rect[0], rect[2]) if side in (SOUTH, NORTH) else (rect[1], rect[3])


def _windows(mesh: Mesh, side: str, rect: cp.Rect, floor_z: float, palette) -> None:
    a0, a1 = _along(side, rect)
    wide, high, sill = WINDOW
    count = int((a1 - a0 - 2 * EDGE + (WINDOW_EVERY - wide)) // WINDOW_EVERY)
    if count < 1:
        return
    start = (a0 + a1) / 2 - (count * WINDOW_EVERY - (WINDOW_EVERY - wide)) / 2
    for index in range(count):
        left = start + index * WINDOW_EVERY
        face_quad(mesh, side, rect, left, left + wide, floor_z + sill, floor_z + sill + high, palette["glass"])


def _hallway(mesh: Mesh, side: str, rect: cp.Rect, floor_z: float, palette) -> None:
    """An open hallway seen from outside: its shade over the parapet, the
    columns in front of it."""
    a0, a1 = _along(side, rect)
    low, high = floor_z + HALLWAY_PARAPET, floor_z + H - BAND[0] / 2
    face_quad(mesh, side, rect, a0 + EDGE, a1 - EDGE, low, high, palette["shade"])
    count = max(1, round((a1 - a0 - 2 * EDGE) / COLUMN_EVERY))
    for index in range(count + 1):
        at = a0 + EDGE + (a1 - a0 - 2 * EDGE) * index / count
        face_quad(mesh, side, rect, at - COLUMN / 2, at + COLUMN / 2, low, high, palette["column"], OUT * 2)


def _stairs_head(mesh: Mesh, rect: cp.Rect, top: float, palette) -> None:
    """The stairs' head over the roof at the west end, the tank on it."""
    x0, y0, x1, y1 = rect
    along, across, high = STAIRS_HEAD
    middle = (y0 + y1) / 2
    hx0, hx1 = x0 + 2, x0 + 2 + along
    campus_box(mesh, (hx0, middle - across / 2, top), (hx1, middle + across / 2, top + high), palette["wall"])
    radius, tall = TANK
    base = top + high
    cx, cy = (hx0 + hx1) / 2, middle
    campus_box(mesh, (cx - radius, cy - 0.3, base), (cx + radius, cy + 0.3, base + 0.4), colors3d.CAMPUS_POST)
    centre = world(cx, cy, FOOT + base + 0.4)
    mesh.lathe(centre, [(0.0, radius), (tall, radius)], colors3d.CAMPUS_TANK, 12)
    lid = [world(cx + radius * cos(2 * pi * k / 12), cy + radius * sin(2 * pi * k / 12), FOOT + base + 0.4 + tall) for k in range(12)]
    mesh.flat(lid, colors3d.CAMPUS_TANK, (0, 0, 1))


# --- the clock tower ----------------------------------------------------------


def _tower(parts: Parts, building: cp.Building, palette) -> None:
    """A floor over the administration building, the passage through its
    ground floor between two piers; the clock on its south and north faces,
    two upright grooves under each."""
    x0, y0, x1, y1 = building.parts[0]
    px0, _, px1, _ = building.passage
    top = building.top
    body = parts.body
    campus_box(body, (x0, y0, 0), (px0, y1, H), palette["wall"])
    campus_box(body, (px1, y0, 0), (x1, y1, H), palette["wall"])
    campus_box(body, (x0, y0, H), (x1, y1, top), palette["wall"])
    high, out = BAND
    campus_box(body, (x0 - out, y0 - out, top - cp.ROOF_PARAPET - high), (x1 + out, y1 + out, top - cp.ROOF_PARAPET), palette["band"])
    radius, under = CLOCK
    rect = (x0, y0, x1, y1)
    for side in (SOUTH, NORTH):
        clock(parts.face, side, rect, ((x0 + x1) / 2, top - under), radius)
        for at in ((x0 + x1) / 2 - 2.0, (x0 + x1) / 2 + 2.0):
            face_quad(parts.face, side, rect, at - 0.3, at + 0.3, H + 0.6, top - under - radius - 0.6, palette["shade"])


def clock(mesh: Mesh, side: str, rect: cp.Rect, middle: tuple[float, float], radius: float) -> None:
    """A round clock on ``side`` of ``rect`` (``middle``: along it, up):
    its rim, its face, the hands at ten past ten."""
    r, z = to_right(side, middle[0]), middle[1]

    def disc(size: float, out: float, color: Rgb, points: int = 28) -> None:
        ring = [(r + size * cos(2 * pi * k / points), z + size * sin(2 * pi * k / points)) for k in range(points)]
        on_side(mesh, side, rect, ring, color, out)

    disc(radius, OUT, colors3d.CLOCK_RIM)
    disc(radius * 0.88, OUT * 2, colors3d.CLOCK_FACE)
    # The hour hand at ten (150 degrees from the right), the minute hand at
    # two (30 degrees).
    for degrees, length, wide in ((150, 0.5, 0.09), (30, 0.78, 0.06)):
        dx, dz = cos(pi * degrees / 180), sin(pi * degrees / 180)
        nx, nz = -dz * wide, dx * wide  # to its left
        tip = (r + dx * radius * length, z + dz * radius * length)
        hand = [(r - nx, z - nz), (tip[0] - nx, tip[1] - nz), (tip[0] + nx, tip[1] + nz), (r + nx, z + nz)]
        on_side(mesh, side, rect, hand, colors3d.CLOCK_HANDS, OUT * 3)


# --- halls and sheds ----------------------------------------------------------

VAULT_SEGMENTS = 10


def _hall(parts: Parts, building: cp.Building, palette) -> None:
    """Walls to two thirds of its height, an arched roof along its long
    side over them, a band of high windows along both long walls."""
    rect = building.parts[0]
    x0, y0, x1, y1 = rect
    walls = building.height * 2 / 3
    rise = building.height - walls
    campus_box(parts.body, (x0, y0, 0), (x1, y1, walls), palette["wall"])
    high, out = FOOT_BAND
    campus_box(parts.body, (x0 - out, y0 - out, 0), (x1 + out, y1 + out, high), palette["foot"])
    along_x = x1 - x0 >= y1 - y0
    long_sides = (SOUTH, NORTH) if along_x else (WEST, EAST)
    for side in long_sides:
        a0, a1 = _along(side, rect)
        count = int((a1 - a0 - 2 * EDGE) // 4.0)
        for index in range(count):
            left = a0 + EDGE + index * (a1 - a0 - 2 * EDGE) / count + 0.4
            face_quad(parts.face, side, rect, left, left + (a1 - a0 - 2 * EDGE) / count - 0.8, walls * 0.55, walls * 0.85, palette["glass"])
    _vault(parts.body, rect, walls, rise, along_x, palette["wall"])


def _vault(mesh: Mesh, rect: cp.Rect, base: float, rise: float, along_x: bool, wall: Rgb) -> None:
    """The arched roof from ``base`` up ``rise``, along x or y; its ends
    filled with the walls' color."""
    x0, y0, x1, y1 = rect
    span = (y1 - y0) if along_x else (x1 - x0)
    arch = [(span * k / VAULT_SEGMENTS, base + rise * sin(pi * k / VAULT_SEGMENTS)) for k in range(VAULT_SEGMENTS + 1)]
    for (a, za), (b, zb) in zip(arch, arch[1:]):
        if along_x:
            corners = [(x0, y0 + a, za), (x1, y0 + a, za), (x1, y0 + b, zb), (x0, y0 + b, zb)]
        else:
            corners = [(x0 + a, y1, za), (x0 + a, y0, za), (x0 + b, y0, zb), (x0 + b, y1, zb)]
        mesh.flat([world(x, y, FOOT + z) for x, y, z in corners], colors3d.CAMPUS_VAULT)
    ends = (WEST, EAST) if along_x else (SOUTH, NORTH)
    for side in ends:
        if along_x:
            points = [(to_right(side, y0 + a), z) for a, z in arch]
        else:
            points = [(to_right(side, x0 + a), z) for a, z in arch]
        points.sort()  # left to right over the top: clockwise; turned round below
        on_side(mesh, side, rect, points[::-1], wall, 0.0)


def _shed(parts: Parts, building: cp.Building) -> None:
    """Posts along its long sides, a thin roof over them."""
    x0, y0, x1, y1 = building.parts[0]
    high = building.height
    thick, over = SHED_ROOF
    along_x = x1 - x0 >= y1 - y0
    p = POST / 2
    if along_x:
        count = max(1, round((x1 - x0) / POSTS_EVERY))
        spots = [(x0 + (x1 - x0) * i / count, y) for i in range(count + 1) for y in (y0 + p, y1 - p)]
    else:
        count = max(1, round((y1 - y0) / POSTS_EVERY))
        spots = [(x, y0 + (y1 - y0) * i / count) for i in range(count + 1) for x in (x0 + p, x1 - p)]
    for x, y in spots:
        campus_box(parts.body, (x - p, y - p, 0), (x + p, y + p, high), colors3d.CAMPUS_POST)
    campus_box(parts.body, (x0 - over, y0 - over, high), (x1 + over, y1 + over, high + thick), colors3d.CAMPUS_SHED_ROOF)
