"""M1c-5: what is far away: the sky with its clouds (painted on a dome that
goes with the camera) and, past the school's wall, the town: grass, low
houses and trees, paler the farther off they are. No light falls on any of
it (its shades are in its colors) and nobody gets there.
"""

from __future__ import annotations

from math import atan2, cos, hypot, pi, sin
from random import Random

from panda3d.core import NodePath

from frontend3d.geometry import Mesh, Rgb

# Up the sky: how high (degrees over the horizon), its color there.
SKY: tuple[tuple[float, Rgb], ...] = (
    (-90, (214, 232, 226)),
    (-1, (214, 232, 226)),
    (0, (222, 240, 248)),
    (6, (200, 230, 248)),
    (16, (160, 210, 245)),
    (34, (116, 182, 238)),
    (60, (84, 156, 226)),
    (90, (72, 142, 218)),
)
HORIZON: Rgb = SKY[2][1]
CLOUD, CLOUD_FOOT = (255, 255, 255), (226, 238, 248)
DOME_M = 100.0  # its radius: inside the lens's far plane, behind everything
AROUND = 48  # how many faces round

WALL: Rgb = (226, 218, 200)
LAWN: Rgb = (168, 204, 124)
WALLS: tuple[Rgb, ...] = ((244, 236, 218), (232, 222, 206), (222, 230, 232), (240, 224, 206), (236, 236, 230))
ROOFS: tuple[Rgb, ...] = ((204, 124, 98), (126, 152, 172), (176, 140, 112), (150, 160, 162), (122, 168, 156))
TREES: tuple[Rgb, ...] = ((124, 178, 98), (110, 164, 92), (140, 190, 108))
WINDOW: Rgb = (150, 180, 200)
SIDE = 0.86  # how bright a wall away from the sun is
# Metres past the school's wall.
NEAR, FAR = 6.0, 95.0
HOUSES = 150
WOODS = 190
HAZE = 0.72  # the share of the horizon's color at the far end
FOOT = -0.08  # m: the ground


def sky_dome() -> NodePath:
    """Centred on the origin; see ``hang_sky``."""
    mesh = Mesh("sky")
    rows = []
    for up, color in SKY:
        rows.append([mesh.corner(_on_dome(360 * side / AROUND, up), (0, 0, 1), color) for side in range(AROUND + 1)])
    for low, high in zip(rows, rows[1:]):
        for side in range(AROUND):
            # Seen from inside.
            mesh.triangles.append((low[side], high[side + 1], low[side + 1]))
            mesh.triangles.append((low[side], high[side], high[side + 1]))
    random = Random("clouds")
    turn = 0.0
    while turn < 360:
        _cloud(mesh, random, turn, random.uniform(5, 26), random.uniform(14, 30))
        turn += random.uniform(16, 34)
    return NodePath(mesh.node())


def _on_dome(turn: float, up: float, reach: float = DOME_M):
    a, b = pi * turn / 180, pi * up / 180
    return (reach * cos(a) * cos(b), reach * sin(a) * cos(b), reach * sin(b))


def _cloud(mesh: Mesh, random: Random, turn: float, up: float, wide: float) -> None:
    """Heaped white puffs, flat underneath, a little blue along the foot;
    ``wide`` degrees across."""
    puffs = []
    count = random.randint(5, 8)
    for index in range(count):
        share = index / (count - 1) * 2 - 1
        size = wide * (0.20 - 0.11 * abs(share)) * random.uniform(0.8, 1.15)
        puffs.append((turn + share * wide * 0.42, size))
    for color, grow, drop in ((CLOUD_FOOT, 1.0, 0.0), (CLOUD, 0.93, -0.10)):
        for at, size in puffs:
            size *= grow
            foot = up - drop * size
            middle = mesh.corner(_on_dome(at, foot, DOME_M - 1), (0, 0, 1), color)
            edge = [
                mesh.corner(_on_dome(at + size * cos(pi * step / 12), foot + size * 0.85 * sin(pi * step / 12), DOME_M - 1), (0, 0, 1), color)
                for step in range(13)
            ]
            for a, b in zip(edge, edge[1:]):
                mesh.triangles += [(middle, b, a), (middle, a, b)]


def hang_sky(base) -> NodePath:
    """The dome round the camera wherever it goes, behind everything."""
    from panda3d.core import CompassEffect, OmniBoundingVolume

    dome = sky_dome()
    dome.reparentTo(base.camera)
    dome.setEffect(CompassEffect.make(base.render))  # it does not turn with the head
    dome.setLightOff(1)
    dome.setShaderOff(1)
    dome.setDepthWrite(False)
    dome.setDepthTest(False)
    dome.setBin("background", 0)
    dome.node().setBounds(OmniBoundingVolume())
    dome.node().setFinal(True)
    return dome


def town(bounds) -> NodePath:
    """Round ``bounds`` (the school's ground: left, back, right, front, in
    the world's metres)."""
    mesh = Mesh("town")
    left, back, right, front = bounds
    random = Random("town")
    # The ground, in rings: paler and paler.
    rings = [0.0, 6.0, 14.0, 26.0, 44.0, 70.0, 100.0, 170.0]
    for near, far in zip(rings, rings[1:]):
        inner, outer = _ring(bounds, near), _ring(bounds, far)
        for a in range(4):
            b = (a + 1) % 4
            corners = [
                mesh.corner((*at, FOOT), (0, 0, 1), _hazy(LAWN, out))
                for at, out in ((inner[a], near), (outer[a], far), (outer[b], far), (inner[b], near))
            ]
            mesh.triangles += [(corners[0], corners[1], corners[2]), (corners[0], corners[2], corners[3])]
    # The school's wall, its top lighter.
    for (x0, y0), (x1, y1) in zip(_ring(bounds, 0), _ring(bounds, 0)[1:] + _ring(bounds, 0)[:1]):
        low = (min(x0, x1) - 0.15, min(y0, y1) - 0.15, FOOT)
        high = (max(x0, x1) + 0.15, max(y0, y1) + 0.15, 1.9)
        _shaded_box(mesh, low, high, WALL, 0.0)
    things = []
    for make, count in ((_house, HOUSES), (_tree, WOODS)):
        for _ in range(count):
            out = NEAR + (FAR - NEAR) * random.random() ** 0.8
            things.append((out, make))
    for out, make in things:
        x, y = _somewhere(bounds, out, random)
        make(mesh, x, y, out, random)
    node = NodePath(mesh.node())
    node.setLightOff(1)
    node.setShaderOff(1)
    return node


def _ring(bounds, out: float):
    left, back, right, front = bounds
    return [(left - out, back - out), (right + out, back - out), (right + out, front + out), (left - out, front + out)]


def _somewhere(bounds, out: float, random: Random):
    corners = _ring(bounds, out)
    sides = [(a, b, hypot(b[0] - a[0], b[1] - a[1])) for a, b in zip(corners, corners[1:] + corners[:1])]
    at = random.uniform(0, sum(length for _, _, length in sides))
    for (ax, ay), (bx, by), length in sides:
        if at <= length:
            return ax + (bx - ax) * at / length, ay + (by - ay) * at / length
        at -= length
    return corners[0]


def _hazy(color: Rgb, out: float, bright: float = 1.0) -> Rgb:
    share = HAZE * min(1.0, max(0.0, out) / FAR) ** 0.7 + 0.08
    return tuple(round(c * bright + (h - c * bright) * share) for c, h in zip(color, HORIZON))


def _shaded_box(mesh: Mesh, low, high, color: Rgb, out: float) -> None:
    first = len(mesh.rows)
    mesh.box(low, high, color)
    for index in range(first, len(mesh.rows)):
        at, normal, _ = mesh.rows[index]
        bright = 1.0 if normal[2] > 0.5 else (0.97 if normal[1] < -0.5 or normal[0] < -0.5 else SIDE)
        mesh.rows[index] = (at, normal, _hazy(color, out, bright))


def _house(mesh: Mesh, x: float, y: float, out: float, random: Random) -> None:
    """Low: one to three floors, a pitched roof or a flat one, windows."""
    wide, deep = random.uniform(7, 13), random.uniform(6, 10)
    if random.random() < 0.5:
        wide, deep = deep, wide
    high = 3.1 * random.choice((1, 2, 2, 2, 3))
    wall, roof = random.choice(WALLS), random.choice(ROOFS)
    x0, y0, x1, y1 = x - wide / 2, y - deep / 2, x + wide / 2, y + deep / 2
    _shaded_box(mesh, (x0, y0, FOOT), (x1, y1, high), wall, out)
    for floor in range(round(high / 3.1)):
        low = 3.1 * floor + 1.0
        for at in range(int(wide // 2.6)):
            left = x0 + 0.8 + at * 2.6
            for face_y in (y0 - 0.03, y1 + 0.03):
                _pane(mesh, (left, face_y), (left + 1.4, face_y), low, out)
        for at in range(int(deep // 2.6)):
            left = y0 + 0.8 + at * 2.6
            for face_x in (x0 - 0.03, x1 + 0.03):
                _pane(mesh, (face_x, left), (face_x, left + 1.4), low, out)
    if random.random() < 0.7:
        ex0, ey0, ex1, ey1, top = x0 - 0.5, y0 - 0.5, x1 + 0.5, y1 + 0.5, high + min(wide, deep) * 0.28
        if wide >= deep:
            a, b = (ex0 + 1.0, y, top), (ex1 - 1.0, y, top)
            faces = (((ex0, ey0), (ex1, ey0), b, a), ((ex1, ey1), (ex0, ey1), a, b), ((ex1, ey0), (ex1, ey1), b), ((ex0, ey1), (ex0, ey0), a))
        else:
            a, b = (x, ey0 + 1.0, top), (x, ey1 - 1.0, top)
            faces = (((ex1, ey0), (ex1, ey1), b, a), ((ex0, ey1), (ex0, ey0), a, b), ((ex0, ey0), (ex1, ey0), a), ((ex1, ey1), (ex0, ey1), b))
        for number, face in enumerate(faces):
            corners = [(*at, high) if len(at) == 2 else at for at in face]
            mesh.flat(corners, _hazy(roof, out, 1.0 if number in (0, 3) else 0.88))
    else:
        _shaded_box(mesh, (x0 - 0.2, y0 - 0.2, high), (x1 + 0.2, y1 + 0.2, high + 0.5), roof, out)


def _pane(mesh: Mesh, a, b, low: float, out: float) -> None:
    corners = [(*a, low), (*b, low), (*b, low + 1.2), (*a, low + 1.2)]
    color = _hazy(WINDOW, out)
    mesh.flat(corners, color)
    mesh.flat(corners[::-1], color)


def _tree(mesh: Mesh, x: float, y: float, out: float, random: Random) -> None:
    size = random.uniform(1.6, 3.2)
    color = random.choice(TREES)
    first = len(mesh.rows)
    for _ in range(3):
        at = (x + random.uniform(-size, size) * 0.6, y + random.uniform(-size, size) * 0.6, size * random.uniform(0.9, 1.5))
        mesh.ball(at, (size, size * 0.9), color, random, 8)
    for index in range(first, len(mesh.rows)):
        at, normal, shade = mesh.rows[index]
        mesh.rows[index] = (at, normal, _hazy(shade, out, 1.0))
