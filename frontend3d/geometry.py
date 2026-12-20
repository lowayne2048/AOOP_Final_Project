"""T1: boxes as Panda3D geometry (each face its own normal, one color)."""

from __future__ import annotations

from math import cos, hypot, pi, sin, sqrt
from random import Random

from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter

Color = tuple[float, float, float, float]
Rgb = tuple[int, int, int]
ROWS_PER_STEP = 4096  # B7: of a node made a piece at a time (Mesh.node_steps)

# Each face: its normal and its four corners (indexes into the corner
# table, counter-clockwise seen from outside).
_FACES = (
    ((0, 0, -1), (0, 2, 3, 1)),
    ((0, 0, 1), (4, 5, 7, 6)),
    ((0, -1, 0), (0, 1, 5, 4)),
    ((0, 1, 0), (2, 6, 7, 3)),
    ((-1, 0, 0), (0, 4, 6, 2)),
    ((1, 0, 0), (1, 3, 7, 5)),
)


def run_steps(steps):
    """A generator of steps (G2) run to its end: its value."""
    try:
        while True:
            next(steps)
    except StopIteration as done:
        return done.value


def box_node(
    name: str, low: tuple[float, float, float], high: tuple[float, float, float], color: Color,
    rises: tuple[float, float] = (0.0, 0.0), sides: dict[tuple[int, int, int], Color] | None = None,
) -> GeomNode:
    """An axis-aligned box from corner ``low`` to corner ``high``; M2b-2:
    its bottom and its top are as much higher at the end at the larger y as
    ``rises`` says (the sides stay upright); M1c-5: ``sides``, the faces
    (by which way they face) with a color of their own."""
    corners = [
        (
            high[0] if i & 1 else low[0],
            high[1] if i & 2 else low[1],
            (high[2] if i & 4 else low[2]) + (rises[i >> 2] if i & 2 else 0.0),
        )
        for i in range(8)
    ]
    run = high[1] - low[1]
    data = GeomVertexData(name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
    data.setNumRows(24)
    vertex = GeomVertexWriter(data, "vertex")
    normal = GeomVertexWriter(data, "normal")
    tint = GeomVertexWriter(data, "color")
    triangles = GeomTriangles(Geom.UHStatic)
    for face, (direction, indexes) in enumerate(_FACES):
        paint = (sides or {}).get(direction, color)
        if direction[2]:  # square to the slope
            rise = rises[direction[2] > 0]
            length = hypot(run, rise)
            direction = (0, -direction[2] * rise / length, direction[2] * run / length)
        for index in indexes:
            vertex.addData3(*corners[index])
            normal.addData3(*direction)
            tint.addData4(*paint)
        first = face * 4
        triangles.addVertices(first, first + 1, first + 2)
        triangles.addVertices(first, first + 2, first + 3)
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


def disc_node(name: str, radius: float, color: Color, segments: int = 32) -> GeomNode:
    """T1-3: a flat disc of ``radius`` round the origin, facing up (+Z)."""
    from math import cos, pi, sin

    data = GeomVertexData(name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
    data.setNumRows(segments + 1)
    vertex = GeomVertexWriter(data, "vertex")
    normal = GeomVertexWriter(data, "normal")
    tint = GeomVertexWriter(data, "color")
    for index in range(segments + 1):
        if index == 0:
            vertex.addData3(0, 0, 0)
        else:
            angle = 2 * pi * (index - 1) / segments
            vertex.addData3(radius * cos(angle), radius * sin(angle), 0)
        normal.addData3(0, 0, 1)
        tint.addData4(*color)
    triangles = GeomTriangles(Geom.UHStatic)
    for index in range(1, segments + 1):
        triangles.addVertices(0, index, index % segments + 1)  # counter-clockwise from above
    geom = Geom(data)
    geom.addPrimitive(triangles)
    node = GeomNode(name)
    node.addGeom(geom)
    return node


class Mesh:
    """Triangles with a normal and a color at each corner, as one node."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.rows: list[tuple] = []
        self.triangles: list[tuple[int, int, int]] = []

    def corner(self, at, normal, color: Rgb) -> int:
        self.rows.append((at, normal, color))
        return len(self.rows) - 1

    def flat(self, corners, color: Rgb, normal=None) -> None:
        """A flat convex face, counter-clockwise seen from outside."""
        if normal is None:
            normal = _across(corners)
        first = [self.corner(at, normal, color) for at in corners]
        self.triangles += [(first[0], a, b) for a, b in zip(first[1:], first[2:])]

    def box(self, low, high, color: Rgb) -> None:
        (x0, y0, z0), (x1, y1, z1) = low, high
        for face in (
            ((x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)),
            ((x0, y1, z0), (x1, y1, z0), (x1, y0, z0), (x0, y0, z0)),
            ((x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)),
            ((x1, y1, z0), (x0, y1, z0), (x0, y1, z1), (x1, y1, z1)),
            ((x0, y1, z0), (x0, y0, z0), (x0, y0, z1), (x0, y1, z1)),
            ((x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)),
        ):
            self.flat(face, color)

    def lathe(self, centre, rings, color: Rgb, sides: int, rough: float = 0.0, random: Random | None = None) -> None:
        """Round an upright line: ``rings`` (height over the centre, radius)
        from the bottom up; ``rough``: how uneven (a share of the radius)."""
        x, y, z = centre
        points = []
        for height, radius in rings:
            row = []
            for side in range(sides):
                angle = 2 * pi * side / sides
                reach = radius * (1 + (random.uniform(-rough, rough) if rough else 0.0))
                row.append((x + reach * cos(angle), y + reach * sin(angle), z + height))
            points.append(row)
        corners = []
        for level, row in enumerate(points):
            low, high = rings[max(0, level - 1)], rings[min(len(rings) - 1, level + 1)]
            lean = low[1] - high[1]  # inwards as it goes up
            rise = high[0] - low[0]
            shade = level / max(1, len(points) - 1)
            here = _mixed(color, shade)
            line = []
            for side, at in enumerate(row):
                angle = 2 * pi * side / sides
                normal = _unit((cos(angle) * rise, sin(angle) * rise, lean))
                line.append(self.corner(at, normal, here))
            corners.append(line)
        for below, above in zip(corners, corners[1:]):
            for side in range(sides):
                after = (side + 1) % sides
                self.triangles.append((below[side], below[after], above[after]))
                self.triangles.append((below[side], above[after], above[side]))

    def turn(self, first: int, pivot, degrees: float) -> None:
        """Turns the corners from number ``first`` on round the upright line
        at ``pivot`` (x, y), counter-clockwise seen from above."""
        c, s = cos(pi * degrees / 180), sin(pi * degrees / 180)
        for index in range(first, len(self.rows)):
            (x, y, z), (nx, ny, nz), color = self.rows[index]
            x, y = x - pivot[0], y - pivot[1]
            self.rows[index] = (
                (pivot[0] + x * c - y * s, pivot[1] + x * s + y * c, z), (nx * c - ny * s, nx * s + ny * c, nz), color
            )

    def limb(self, start, end, radius: float, color: Rgb) -> None:
        """A four-sided bough from ``start`` to ``end``, thinner there."""
        along = _unit(tuple(b - a for a, b in zip(start, end)))
        side = _unit((along[1], -along[0], 0.0))
        over = (
            side[1] * along[2] - side[2] * along[1],
            side[2] * along[0] - side[0] * along[2],
            side[0] * along[1] - side[1] * along[0],
        )
        ways = (side, over, tuple(-c for c in side), tuple(-c for c in over))
        rows = [
            [self.corner(tuple(c + w * r for c, w in zip(at, way)), way, color) for way in ways]
            for at, r in ((start, radius), (end, radius * 0.6))
        ]
        for a, b in ((0, 1), (1, 2), (2, 3), (3, 0)):
            self.triangles.append((rows[0][a], rows[1][b], rows[0][b]))
            self.triangles.append((rows[0][a], rows[1][a], rows[1][b]))

    def ball(self, centre, radii, color: Rgb, random: Random, sides: int = 9, rough: float = 0.10) -> None:
        """An uneven ball of leaves (darker underneath)."""
        across, up = radii
        rings = [(up * -cos(pi * level / 6), across * sin(pi * level / 6)) for level in range(7)]
        self.lathe(centre, rings, color, sides, rough, random)

    def node(self) -> GeomNode:
        return run_steps(self.node_steps())

    def node_steps(self):
        """B7: ``node`` a piece at a time (a generator: it yields every
        ROWS_PER_STEP corners or triangles, its value is the node)."""
        data = GeomVertexData(self.name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
        data.setNumRows(len(self.rows))
        vertex, normal, tint = (GeomVertexWriter(data, name) for name in ("vertex", "normal", "color"))
        for index, (at, facing, color) in enumerate(self.rows, 1):
            vertex.addData3(*at)
            normal.addData3(*facing)
            tint.addData4(color[0] / 255, color[1] / 255, color[2] / 255, 1)
            if index % ROWS_PER_STEP == 0:
                yield
        triangles = GeomTriangles(Geom.UHStatic)
        for index, corners in enumerate(self.triangles, 1):
            triangles.addVertices(*corners)
            if index % ROWS_PER_STEP == 0:
                yield
        geom = Geom(data)
        geom.addPrimitive(triangles)
        node = GeomNode(self.name)
        node.addGeom(geom)
        return node


def _unit(v):
    length = sqrt(sum(c * c for c in v)) or 1.0
    return tuple(c / length for c in v)


def _across(corners):
    (ax, ay, az), (bx, by, bz), (cx, cy, cz) = corners[:3]
    ux, uy, uz, vx, vy, vz = bx - ax, by - ay, bz - az, cx - ax, cy - ay, cz - az
    return _unit((uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx))


def _mixed(color: Rgb, share: float) -> Rgb:
    """``color`` from three quarters as bright (0) to all of it (1)."""
    bright = 0.74 + 0.26 * share
    return tuple(round(c * bright) for c in color)
