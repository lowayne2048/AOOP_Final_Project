"""A pupil's shape (looks3d.Look says which): rounded parts made here from
triangles, no model files. The feet at the origin, facing +Y; every part
that moves is a node of its own that turns about its joint (``PARTS``:
shoulders, elbows, hips, knees, ankles, the neck), and a skirt gives way to the
legs under it (``sway``); whoever sits wears another, over their lap
(``sit``). How they move: motion3d.

Sizes are metres for someone 1.60 m (a girl) or 1.70 m (a boy) tall; the
whole figure is scaled to its height, and fitted across to the body that
collides (NPC.body).
"""

from __future__ import annotations

from array import array
from itertools import chain
from math import cos, hypot, pi, radians, sin, sqrt
from struct import Struct

from panda3d.core import (
    Geom,
    GeomNode,
    GeomTriangles,
    GeomVertexAnimationSpec,
    GeomVertexArrayFormat,
    GeomVertexData,
    GeomVertexFormat,
    GeomVertexWriter,
    InternalName,
    LMatrix4f,
    NodePath,
    SliderTable,
    SparseArray,
    UserVertexSlider,
)

from frontend3d import colors3d as c
from frontend3d.geometry import Mesh, Rgb
from frontend3d.looks3d import Look

PARTS = {  # each part, and the one it hangs from
    "trunk": None, "head": "trunk",
    "arm_left": "trunk", "arm_right": "trunk", "forearm_left": "arm_left", "forearm_right": "arm_right",
    "leg_left": None, "leg_right": None, "shin_left": "leg_left", "shin_right": "leg_right",
    "foot_left": "shin_left", "foot_right": "shin_right",
}
ANKLE_M = 0.075  # over the floor
WAIST_M = 0.95  # a trunk leans and turns about it
SKIRT_SWAY_M = 0.160  # how far a skirt's hem goes out at the most
MOST_SWAY = {"front": 2.8, "back": 1.0}
AROUND = 36  # faces round a trunk or a head
FACE_LAYER = 0.0004  # m between a face's layers: no outline between them

Point = tuple[float, float, float]


def mixed(a: Rgb, b: Rgb, share: float) -> Rgb:
    return tuple(round(x + (y - x) * share) for x, y in zip(a, b))


def between(rows, at: float):
    """``rows`` ((where, value, ...), ...) read at ``at``: a smooth curve
    through them all."""
    if at <= rows[0][0]:
        return rows[0][1:]
    for index in range(len(rows) - 1):
        low, high = rows[index], rows[index + 1]
        if at <= high[0]:
            before, after = rows[max(0, index - 1)], rows[min(len(rows) - 1, index + 2)]
            run = high[0] - low[0]
            s = (at - low[0]) / run
            found = []
            for a, b, c_, d in zip(before[1:], low[1:], high[1:], after[1:]):
                rise = (c_ - a) / (high[0] - before[0]) * run
                fall = (d - b) / (after[0] - low[0]) * run
                found.append(
                    b * (1 + 2 * s) * (1 - s) ** 2 + rise * s * (1 - s) ** 2 + c_ * s * s * (3 - 2 * s) + fall * s * s * (s - 1)
                )
            return tuple(found)
    return rows[-1][1:]


class Skin(Mesh):
    """A Mesh that takes whole grids of points."""

    def grid(self, rows: list[list[Point]], color, closed: bool = True, both: bool = False) -> None:
        """Rows from the bottom up, each counter-clockwise seen from above
        (``closed``: all the way round). ``color``: one, or of (row,
        column). ``both``: seen from inside too."""
        count = len(rows[0])
        paint = color if callable(color) else lambda row, column: color
        points = [at for row in rows for at in row]
        sums = [[0.0, 0.0, 0.0] for _ in points]
        faces = []
        for start in range(0, len(points) - count, count):
            for k in range(count if closed else count - 1):
                a, b = start + k, start + (k + 1) % count
                c_, d = b + count, a + count
                for corners in ((a, b, c_), (a, c_, d)):
                    across = _cross(points[corners[0]], points[corners[1]], points[corners[2]])
                    x, y, z = across
                    if x * x + y * y + z * z < 1e-18:
                        continue
                    faces.append(corners)
                    for corner in corners:
                        total = sums[corner]
                        total[0] += x
                        total[1] += y
                        total[2] += z
        tints = [paint(r, k) for r in range(len(rows)) for k in range(count)]
        normals = [_unit(total) for total in sums]
        first = len(self.rows)
        self.rows += zip(points, normals, tints)
        self.triangles += [(first + a, first + b, first + d) for a, b, d in faces]
        if both:
            first = len(self.rows)
            self.rows += [(at, (-x, -y, -z), tint) for at, (x, y, z), tint in zip(points, normals, tints)]
            self.triangles += [(first + d, first + b, first + a) for a, b, d in faces]

    def tube(self, rings, color, sides: int = 14, capped: tuple[bool, bool] = (True, True)) -> None:
        """``rings``: (x, y, z, half width, half depth) from the bottom up."""
        rows = [[_round(ring, 2 * pi * k / sides) for k in range(sides)] for ring in rings]
        self.grid(rows, color)
        paint = color if callable(color) else lambda row, column: color
        if capped[0]:
            self.flat(rows[0][::-1], paint(0, 0))
        if capped[1]:
            self.flat(rows[-1], paint(len(rows) - 1, 0))

    def node(self) -> GeomNode:
        """As Mesh.node, written all at once: several times as fast."""
        pack = Struct("=6f4B").pack
        corners = b"".join([pack(*at, *facing, *color, 255) for at, facing, color in self.rows])
        data = GeomVertexData(self.name, GeomVertexFormat.getV3n3c4(), Geom.UHStatic)
        data.uncleanSetNumRows(len(self.rows))
        data.modifyArrayHandle(0).copyDataFrom(corners)
        triangles = GeomTriangles(Geom.UHStatic)
        triangles.setIndexType(Geom.NTUint32)
        numbers = triangles.modifyVertices(3 * len(self.triangles))
        numbers.modifyHandle().copyDataFrom(array("I", chain.from_iterable(self.triangles)).tobytes())
        geom = Geom(data)
        geom.addPrimitive(triangles)
        node = GeomNode(self.name)
        node.addGeom(geom)
        return node

    def ball(self, at: Point, radii: Point, color: Rgb, sides: int = 10) -> None:  # type: ignore[override]
        rings = [
            (at[0], at[1], at[2] - radii[2] * cos(pi * level / 6), radii[0] * sin(pi * level / 6) + 1e-5, radii[1] * sin(pi * level / 6) + 1e-5)
            for level in range(7)
        ]
        self.tube(rings, color, sides)


def _round(ring, turn: float) -> Point:
    x, y, z, wide, deep = ring
    return (x - wide * sin(turn), y + deep * cos(turn), z)


def _cross(a, b, c_):
    ux, uy, uz, vx, vy, vz = b[0] - a[0], b[1] - a[1], b[2] - a[2], c_[0] - a[0], c_[1] - a[1], c_[2] - a[2]
    return (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)


def _unit(v):
    x, y, z = v
    length = sqrt(x * x + y * y + z * z) or 1.0
    return (x / length, y / length, z / length)


# --- sizes --------------------------------------------------------------------

# A head by the height over the chin: half width, how far the face and the
# back of it are from its middle.
HEAD = {
    "female": (
        (0.000, 0.016, 0.066, 0.010), (0.010, 0.034, 0.078, 0.028), (0.030, 0.056, 0.085, 0.056), (0.060, 0.073, 0.087, 0.078),
        (0.095, 0.080, 0.087, 0.088), (0.130, 0.080, 0.087, 0.091), (0.165, 0.072, 0.077, 0.084), (0.192, 0.053, 0.055, 0.062),
        (0.208, 0.028, 0.028, 0.034), (0.213, 0.004, 0.004, 0.004),
    ),
    "male": (
        (0.000, 0.022, 0.070, 0.012), (0.010, 0.040, 0.082, 0.030), (0.034, 0.060, 0.088, 0.056), (0.066, 0.074, 0.089, 0.080),
        (0.100, 0.080, 0.089, 0.092), (0.136, 0.080, 0.088, 0.094), (0.172, 0.072, 0.077, 0.086), (0.200, 0.052, 0.054, 0.062),
        (0.216, 0.028, 0.028, 0.034), (0.221, 0.004, 0.004, 0.004),
    ),
}
CHIN = {"female": 1.372, "male": 1.464}  # over the floor
HEAD_SIZE = {"female": 1.17, "male": 1.13}  # as drawn: larger than life
# m the hair stands off the head, by its style (else 0.013).
VOLUMES = {"buzz": 0.005, "parted_boy": 0.018, "middle_part": 0.018, "fluffy": 0.027, "wavy": 0.021, "bun": 0.010,
           "curly_crop": 0.013, "spiky": 0.018, "one_eye": 0.018, "medium": 0.016, "long_wavy": 0.016}
FACE_FORWARD = 0.012  # the head's middle before the trunk's

# A trunk by the height: half width, half depth.
BLOUSE_SHAPE = (
    (0.925, 0.136, 0.097), (0.985, 0.128, 0.090), (1.06, 0.131, 0.092), (1.15, 0.138, 0.099), (1.23, 0.138, 0.094),
    (1.285, 0.124, 0.080), (1.315, 0.100, 0.066), (1.335, 0.066, 0.053), (1.348, 0.044, 0.044),
)
SHIRT_SHAPE = (
    (0.955, 0.146, 0.094), (1.00, 0.151, 0.102), (1.10, 0.155, 0.105), (1.22, 0.162, 0.108), (1.32, 0.163, 0.101),
    (1.375, 0.154, 0.086), (1.408, 0.122, 0.071), (1.430, 0.080, 0.058), (1.442, 0.054, 0.053),
)


class Figure:
    """``node``: the figure, as tall as its look says. Made at once, or
    (``at_once`` False) a step at a time (``step``, ``finish``): one takes
    some tens of milliseconds, too long for one frame of the game."""

    def __init__(self, look: Look, shoulders_m: float, depth_m: float, at_once: bool = True) -> None:
        self.look = look
        self.body = (shoulders_m, depth_m)
        self.girl = look.gender == "female"
        self.skin = c.SKINS[look.skin]
        self.hair = c.HAIRS[look.hair]
        self.meshes = {name: Skin(name) for name in PARTS}
        self.pivots: dict[str, Point] = {name: (0.0, 0.0, 0.0) for name in PARTS} | {"trunk": (0.0, 0.0, WAIST_M)}
        self.build = {"slim": 0.93, "average": 1.0, "sturdy": 1.08}[look.build]
        self.volume = VOLUMES.get(look.style, 0.013)
        self.shape = BLOUSE_SHAPE if self.girl else SHIRT_SHAPE
        self.chin = CHIN[look.gender]
        self.head_shape = HEAD[look.gender]
        self._read: dict[tuple[bool, float], tuple] = {}
        self.node: NodePath | None = None
        self.joints: dict[str, NodePath] = {}
        self.sliders: dict[str, UserVertexSlider] = {}
        self.lift = 1.0  # its scale up the body
        self.skirts: tuple[NodePath, NodePath] | None = None  # standing, sitting
        self._inner = NodePath("figure")
        self._steps = [
            self._trunk_skin, *((self._blouse, self._skirt, self._lap) if self.girl else (self._shirt, self._trousers)),
            self._legs, self._arms, self._head, self._face, self._hair,
            *(lambda step=step, name=name: step(name) for name in PARTS for step in (self._about_joint, self._join)), self._fit,
        ]
        if at_once:
            self.finish()

    def step(self) -> bool:
        """The next step; True once ``node`` is there."""
        if self._steps:
            self._steps.pop(0)()
        return not self._steps

    def finish(self) -> NodePath:
        while not self.step():
            pass
        return self.node

    def _about_joint(self, name: str) -> None:
        mesh, (x, y, z) = self.meshes[name], self.pivots[name]
        mesh.rows = [((at[0] - x, at[1] - y, at[2] - z), normal, color) for at, normal, color in mesh.rows]

    def _join(self, name: str) -> None:
        """A part's triangles as a node that turns about its joint."""
        above = PARTS[name]
        joint = (self._inner if above is None else self.joints[above]).attachNewNode(name)
        joint.attachNewNode(self.meshes[name].node())
        joint.setPos(*(a - b for a, b in zip(self.pivots[name], self.pivots[above] if above else (0.0, 0.0, 0.0))))
        if name == "head":
            joint.setScale(HEAD_SIZE[self.look.gender])
        if name == "trunk" and self.girl:  # (beside it: it does not lean along)
            standing = self._inner.attachNewNode(self._skirt_node())
            self.skirts = standing, NodePath(self.lap.node())
        self.joints[name] = joint

    def _fit(self) -> None:
        """As tall as its look, and within the body that collides."""
        shoulders, depth = self.body
        low, high = self._inner.getTightBounds()
        scale = self.look.height / high.z
        across = min(scale, shoulders / 2 / max(-low.x, high.x))
        deep = min(scale, depth / (high.y - low.y))
        self._inner.setScale(across, deep, scale)
        # What sticks out before or behind (toes, a tail of hair) within it.
        self._inner.setY(max(0.0, -depth / 2 - low.y * deep) + min(0.0, depth / 2 - high.y * deep))
        self.lift = scale
        if self.skirts is not None:
            self.skirts[1].reparentTo(self._inner)
            self.skirts[1].stash()
        self.node = NodePath(f"person-{self.look.gender}")
        self._inner.reparentTo(self.node)
        self.meshes = {}

    @property
    def body_node(self) -> NodePath:
        """All of it but where it stands: what goes up and down as it walks."""
        return self._inner

    def sway(self, front: float, back: float) -> None:
        """The skirt's hem out before and behind (1: as far as in a stride;
        sitting down, further before)."""
        for name, out in (("front", front), ("back", back)):
            if name in self.sliders:
                self.sliders[name].setSlider(max(0.0, min(MOST_SWAY[name], out)))

    def sit(self, thigh: float | None) -> None:
        """The skirt over the lap of someone whose thighs are ``thigh``
        degrees up; None: standing."""
        if self.skirts is None:
            return
        standing, lap = self.skirts
        if thigh is None:
            lap.stash()
            standing.unstash()
            return
        standing.stash()
        lap.unstash()
        # It is made for thighs at 90: sloped as they are, and as much
        # thicker up and down about their joints.
        rise, hip = radians(thigh), self.pivots["leg_left"][2]
        thick = 1 / sin(rise)
        lap.setMat(LMatrix4f(1, 0, 0, 0, 0, sin(rise), -cos(rise), 0, 0, 0, thick, 0, 0, 0, hip * (1 - thick), 1))

    def _size(self, height: float) -> tuple[float, float]:
        """The trunk's half width and half depth at ``height``."""
        found = self._read.get((True, height))
        if found is None:
            found = self._read[True, height] = between(self.shape, height)
        return found

    def _head_size(self, height: float) -> tuple[float, float, float]:
        found = self._read.get((False, height))
        if found is None:
            found = self._read[False, height] = between(self.head_shape, height)
        return found

    # --- the trunk ------------------------------------------------------------

    def _trunk(self, turn: float, height: float, out: float = 0.0) -> Point:
        wide, deep = self._size(height)
        wide, deep = wide * self.build + out, deep * self.build + out
        return (-wide * sin(turn), deep * cos(turn), height)

    def _trunk_skin(self) -> None:
        color = c.BLOUSE
        heights = [row[0] for row in self.shape]
        heights = sorted({*heights, *((a + b) / 2 for a, b in zip(heights, heights[1:]))})
        mesh = self.meshes["trunk"]
        rows = [[self._trunk(2 * pi * k / AROUND, z) for k in range(AROUND)] for z in heights]
        mesh.grid(rows, color)
        mesh.flat(rows[0][::-1], mixed(color, (90, 90, 100), 0.35))
        neck = self.chin + 0.045
        wide = 0.036 if self.girl else 0.048
        mesh.tube([(0, 0, heights[-1] - 0.05, wide * 1.12, wide * 1.12), (0, 0.002, heights[-1] + 0.01, wide, wide), (0, 0.008, neck, wide * 0.96, wide)],
                  self.skin, capped=(False, False))

    def _on_trunk(self, x: float, height: float, out: float) -> Point:
        """On its front, ``x`` to the side."""
        wide, deep = self._size(height)
        wide, deep = wide * self.build, deep * self.build
        return (x, deep * sqrt(max(0.0, 1 - (x / wide) ** 2)) + out, height)

    def _blouse(self) -> None:
        mesh = self.meshes["trunk"]
        # The sailor collar: from the neck over the shoulders, a square down
        # the back, its two ends meeting in a V on the chest.
        top, point, back = 1.346, 1.165, 1.175

        def edges(turn: float) -> tuple[float, float]:
            """(inner, outer) heights of it at ``turn`` (0: the front)."""
            side = abs((turn + pi) % (2 * pi) - pi)
            inner = point + (top - point) * min(1.0, side / 0.95) ** 0.9
            if side < 1.35:
                outer = point - 0.012 + (1.262 - point) * (side / 1.35) ** 1.15
            elif side < 2.0:
                outer = 1.25 - 0.004 * (side - 1.35)
            else:
                outer = back
            return inner, min(outer, inner - 0.006)

        turns = sorted({*(2 * pi * k / 48 for k in range(48)), 1.999, 2.001, 2 * pi - 1.999, 2 * pi - 2.001, 0.02, 2 * pi - 0.02})
        # Over the blouse's front: the skin down to its neckline.
        rows = []
        for height in (1.285, 1.295, 1.310, 1.325, 1.338, 1.3478):
            reach = min(1.02, 1.04 * ((height - point) / (top - point)) ** 1.1)
            rows.append([self._trunk(reach * (1 - 2 * k / 10) * -1, height, 0.002) for k in range(11)][::-1])
        mesh.grid([row[::-1] for row in rows], self.skin, closed=False)
        steps = 7

        def sheet(first: float, last: float, out: float, color: Rgb) -> None:
            rows = []
            for step in range(steps + 1):
                share = last + (first - last) * step / steps
                row = []
                for turn in turns:
                    inner, outer = edges(turn)
                    row.append(self._trunk(turn, inner + (outer - inner) * share, out))
                rows.append(row)
            mesh.grid(rows, color, both=True)

        self._steps[:0] = [
            lambda: sheet(0.0, 1.0, 0.008, c.SAILOR),
            lambda: sheet(0.72, 0.79, 0.0086, c.SAILOR_LINE),
            lambda: sheet(0.86, 0.93, 0.0086, c.SAILOR_LINE),
        ]
        # The scarf: through a knot under the V, two ends hanging.
        scarf = c.GRADES[self.look.grade]
        for side in (-1, 1):
            rows = []
            for height, inner, outer in ((0.985, 0.020, 0.024), (1.00, 0.004, 0.044), (1.09, 0.001, 0.034), (1.150, 0.0, 0.013)):
                at = [self._on_trunk(side * across, height, 0.014) for across in (inner, (inner + outer) / 2, outer)]
                at[1] = (at[1][0], at[1][1] + 0.005, at[1][2])
                rows.append(at[:: -side])
            mesh.grid(rows, scarf if side > 0 else mixed(scarf, (20, 30, 50), 0.18), closed=False, both=True)
        knot = self._on_trunk(0.0, 1.150, 0.014)
        mesh.tube([(0, knot[1], 1.132, 0.013, 0.008), (0, knot[1] + 0.002, 1.150, 0.019, 0.013), (0, knot[1], 1.172, 0.014, 0.008)], scarf, 8)

    def _shirt(self) -> None:
        mesh, open_ = self.meshes["trunk"], self.look.untidy
        point = 1.33 if open_ else 1.372  # where the collar meets
        # The skin between the collar's ends.
        low, high = point - (0.035 if open_ else 0.0), 1.436
        rows = [[self._on_trunk((1 - k / 3) * 0.040 * step / 5, low + (high - low) * step / 5, 0.003) for k in range(7)] for step in range(6)]
        mesh.grid(rows, self.skin, closed=False)
        # The collar: up round the neck and folded down over itself, its
        # ends pointed.
        tip = 1.335 if open_ else 1.350
        edge = ((0.0, point + 0.030), (0.10, point + 0.026), (0.40, tip), (0.95, 1.408), (1.5, 1.424), (pi, 1.424))
        turns = [0.10 + (2 * pi - 0.20) * k / 48 for k in range(49)]
        rows = []
        for share in (1.0, 0.75, 0.5, 0.25, 0.0):
            row = []
            for turn in turns:
                side = _side(turn)
                fold = 1.468 - 0.030 * max(0.0, 1 - side / 1.2) - (0.02 * max(0.0, 1 - side / 0.8) if open_ else 0.0)
                wide = 0.058 + 0.004 * max(0.0, 1 - side / 1.0)
                top = (-wide * sin(turn), wide * cos(turn), fold)
                low = self._trunk(turn, _line(edge, side), 0.008)
                reach = min(1.0, 0.094 / hypot(low[0], low[1]))
                low = (low[0] * reach, low[1] * reach, low[2])
                bulge = 0.006 * sin(pi * share)
                row.append((top[0] + (low[0] - top[0]) * share - bulge * sin(turn), top[1] + (low[1] - top[1]) * share + bulge * cos(turn), top[2] + (low[2] - top[2]) * share))
            rows.append(row)
        mesh.grid(rows, c.BLOUSE, closed=False, both=True)
        # The front's hem, its buttons, a pocket.
        low = 0.965
        for x in (-0.013, 0.013):
            strip = [[self._on_trunk(x + w, low + (point - low) * k / 6, 0.0025) for w in (0.0011, -0.0011)] for k in range(7)]
            mesh.grid(strip, mixed(c.BLOUSE, (120, 130, 150), 0.30), closed=False)
        for k in range(5):
            x, y, z = self._on_trunk(0, 1.01 + k * 0.078, 0.003)
            mesh.tube([(x, y, z - 0.005, 0.001, 0.001), (x, y, z - 0.003, 0.0045, 0.002), (x, y, z + 0.003, 0.0045, 0.002), (x, y, z + 0.005, 0.001, 0.001)], c.BUTTON, 8)
        pocket = [(0.048, 1.205), (0.108, 1.205), (0.108, 1.275), (0.048, 1.275)]
        line = mixed(c.BLOUSE, (120, 130, 150), 0.30)
        for (ax, az), (bx, bz) in zip(pocket, pocket[1:] + pocket[:1]):
            thick = 0.0011
            if az == bz:
                rows = [[self._on_trunk(x, az + dz, 0.0025) for x in (max(ax, bx), (ax + bx) / 2, min(ax, bx))] for dz in (-thick, thick)]
            else:
                rows = [[self._on_trunk(ax + dx, z, 0.0025) for dx in (thick, -thick)] for z in (min(az, bz), max(az, bz))]
            mesh.grid(rows, line, closed=False)

    def _skirt(self) -> None:
        """Pleated, closed underneath: there is nothing to see there."""
        mesh, count = Skin("skirt"), 26
        self.skirt = mesh
        rows = []
        for height, wide, deep, fold in ((0.500, 0.190, 0.136, 0.090), (0.70, 0.172, 0.126, 0.065), (0.82, 0.152, 0.112, 0.04), (0.92, 0.126, 0.089, 0.0), (0.965, 0.112, 0.076, 0.0)):
            row = []
            for k in range(count * 2):
                # Knife pleats: each rises slowly and drops at once.
                turn = 2 * pi * ((k // 2) + (0.82 if k % 2 else 0.0)) / count
                out = 1 + (fold if k % 2 else 0.0) - fold
                row.append((-wide * self.build * out * sin(turn), deep * self.build * out * cos(turn), height))
            rows.append(row)
        # (Every face by itself, or the pleats would be rounded off.)
        for low, high in zip(rows, rows[1:]):
            for k in range(len(low)):
                n = (k + 1) % len(low)
                mesh.flat([low[k], low[n], high[n], high[k]], c.PLEATS if k % 2 == 0 else mixed(c.PLEATS, (0, 0, 0), 0.22))
        under = [(x * 0.98, y * 0.98, z + 0.012) for x, y, z in rows[0]]
        mesh.flat(under[::-1], c.PLEATS_UNDER)

    def _lap(self) -> None:
        """The same skirt on someone sitting: from the waist over both
        thighs, held level, and under them; closed before the knees."""
        self.lap = mesh = Skin("lap")
        b, count = self.build, 26
        thigh = 0.064 + 0.060 * b  # to the outer side of one
        # From the waist to the hem, where (y, height) its front, sides and
        # back are, how wide it is, how square.
        shape = (
            ((0.076 * b, 0.965), (0.0, 0.965), (-0.076 * b, 0.965), 0.112 * b, 1.0),
            ((0.092 * b, 0.930), (0.0, 0.915), (-0.094 * b, 0.900), 0.130 * b, 1.0),
            ((0.112 * b, 0.912), (0.01, 0.865), (-0.112 * b, 0.820), 0.152 * b, 0.9),
            ((0.150, 0.834 + 0.072 * b), (0.05, 0.825), (-0.105 * b, 0.762), thigh + 0.030, 0.75),
            ((0.200, 0.834 + 0.068 * b), (0.12, 0.820), (-0.06, 0.809 - 0.072 * b), thigh + 0.026, 0.6),
            ((0.250, 0.834 + 0.064 * b), (0.21, 0.820), (0.10, 0.807 - 0.068 * b), thigh + 0.022, 0.55),
            ((0.300, 0.834 + 0.059 * b), (0.30, 0.820), (0.30, 0.806 - 0.061 * b), thigh + 0.020, 0.55),
        )
        rows = []
        for front, side, back, wide, square in shape:
            row = []
            for k in range(count * 2):
                turn = 2 * pi * ((k // 2) + (0.82 if k % 2 else 0.0)) / count  # pleats as _skirt's
                out = 1.0 if k % 2 else 0.975
                end = front if cos(turn) > 0 else back
                share, across = out * abs(cos(turn)) ** square, out * abs(sin(turn)) ** square
                row.append((-wide * across * (1 if sin(turn) > 0 else -1), *(s + (e - s) * share for s, e in zip(side, end))))
            rows.append(row)
        for low, high in zip(rows[1:], rows):
            for k in range(len(low)):
                n = (k + 1) % len(low)
                mesh.flat([low[k], low[n], high[n], high[k]], c.PLEATS if k % 2 == 0 else mixed(c.PLEATS, (0, 0, 0), 0.22))
        mesh.flat([(x * 0.98, y - 0.008, 0.82 + (z - 0.82) * 0.98) for x, y, z in rows[-1]][::-1], c.PLEATS_UNDER)

    def _skirt_node(self) -> GeomNode:
        """The skirt, its hem free to give way before and behind
        (``sway``): vertices the sliders "front" and "back" move."""
        ways = {"front": 1, "back": -1}
        columns = GeomVertexArrayFormat()
        columns.addColumn("vertex", 3, Geom.NTFloat32, Geom.CPoint)
        columns.addColumn("normal", 3, Geom.NTFloat32, Geom.CNormal)
        columns.addColumn("color", 4, Geom.NTUint8, Geom.CColor)
        for name in ways:
            columns.addColumn(InternalName.getMorph("vertex", name), 3, Geom.NTFloat32, Geom.CMorphDelta)
        layout, moved = GeomVertexFormat(), GeomVertexAnimationSpec()
        moved.setPanda()
        layout.addArray(columns)
        layout.setAnimation(moved)
        rows = self.skirt.rows
        data = GeomVertexData("skirt", GeomVertexFormat.registerFormat(layout), Geom.UHStatic)
        data.setNumRows(len(rows))
        vertex, normal, tint = (GeomVertexWriter(data, name) for name in ("vertex", "normal", "color"))
        out = {name: GeomVertexWriter(data, InternalName.getMorph("vertex", name)) for name in ways}
        for (x, y, z), facing, color in rows:
            vertex.addData3(x, y, z)
            normal.addData3(*facing)
            tint.addData4(color[0] / 255, color[1] / 255, color[2] / 255, 1)
            below = max(0.0, (0.90 - z) / 0.40)
            for name, way in ways.items():
                reach = min(1.0, max(0.0, way * y / (0.136 * self.build)) * 1.8)
                out[name].addData3(0, way * SKIRT_SWAY_M * below * reach, 0.02 * below * reach)
        table, all_rows = SliderTable(), SparseArray()
        all_rows.setRange(0, len(rows))
        for name in ways:
            self.sliders[name] = UserVertexSlider(name)
            table.addSlider(self.sliders[name], all_rows)
        data.setSliderTable(SliderTable.registerTable(table))
        triangles = GeomTriangles(Geom.UHStatic)
        for corners in self.skirt.triangles:
            triangles.addVertices(*corners)
        geom = Geom(data)
        geom.addPrimitive(triangles)
        node = GeomNode("skirt")
        node.addGeom(geom)
        return node

    def _trousers(self) -> None:
        mesh = self.meshes["trunk"]
        b = self.build
        mesh.tube([(0, -0.002, 0.785, 0.120 * b, 0.070 * b), (0, -0.002, 0.835, 0.143 * b, 0.094 * b), (0, -0.002, 0.89, 0.150 * b, 0.103 * b), (0, 0, 0.96, 0.146 * b, 0.097 * b)],
                  c.BLACK_TROUSERS, 22, (True, False))
        if self.look.untidy:  # the shirt out over them
            rows = [[(-w * b * sin(2 * pi * k / AROUND), d * b * cos(2 * pi * k / AROUND), z + 0.012 * cos(4 * pi * k / AROUND)) for k in range(AROUND)]
                    for z, w, d in ((0.845, 0.166, 0.115), (0.90, 0.164, 0.113), (0.985, 0.158, 0.106))]
            mesh.grid(rows, c.BLOUSE, both=True)
            return
        mesh.tube([(0, 0, 0.946, 0.149 * b, 0.100 * b), (0, 0, 0.978, 0.150 * b, 0.101 * b)], c.BELT, 22)
        front = 0.100 * b
        mesh.box((-0.018, front - 0.004, 0.948), (0.018, front + 0.005, 0.976), c.BUCKLE)
        mesh.box((-0.011, front, 0.954), (0.011, front + 0.0055, 0.970), c.BELT)

    # --- the limbs --------------------------------------------------------------

    def _legs(self) -> None:
        """A thigh and a shin each, round where they meet at the knee."""
        b, look = self.build, self.look

        def scaled(rings):
            return [(x, y, z, w * b, d * b) for x, y, z, w, d in rings]

        for side, name in ((-1, "left"), (1, "right")):
            thigh, shin = self.meshes[f"leg_{name}"], self.meshes[f"shin_{name}"]
            if self.girl:
                x = side * 0.062
                self.pivots[f"leg_{name}"], self.pivots[f"shin_{name}"] = (x, 0, 0.82), (x, 0, 0.44)
                tights = look.socks == "tights" and not look.untidy
                skin = c.TIGHTS if tights else self.skin
                thigh.tube(scaled([(x, 0.0, 0.405, 0.016, 0.018), (x, 0.0, 0.418, 0.034, 0.038), (x, -0.002, 0.44, 0.0435, 0.048), (x, -0.004, 0.47, 0.047, 0.051),
                                   (x * 1.02, 0.0, 0.56, 0.055, 0.060), (x * 1.04, 0.0, 0.70, 0.066, 0.072)]), skin)
                calf = [(x, -0.022, 0.050, 0.026, 0.032), (x, -0.020, 0.095, 0.026, 0.031), (x, -0.016, 0.18, 0.035, 0.041), (x, -0.016, 0.28, 0.044, 0.050),
                        (x, -0.006, 0.37, 0.041, 0.046), (x, -0.001, 0.395, 0.0435, 0.0485), (x, 0.0, 0.405, 0.0425, 0.0475)]
                knee = [(x, -0.002, 0.44, 0.0432, 0.0477), (x, 0.0, 0.462, 0.034, 0.038), (x, 0.0, 0.475, 0.016, 0.018)]
                if tights:
                    shin.tube(scaled([*calf[:5], (x, -0.001, 0.40, 0.041, 0.046), *knee]), skin)
                elif look.untidy:  # short socks
                    shin.tube(scaled([(x, -0.020, 0.095, 0.024, 0.029), (x, -0.016, 0.18, 0.033, 0.039), (x, -0.016, 0.28, 0.042, 0.048), (x, -0.006, 0.37, 0.039, 0.044),
                                      (x, 0.0, 0.40, 0.041, 0.046), *knee]), skin)
                    shin.tube(scaled([*calf[:2], (x, -0.019, 0.125, 0.030, 0.035), (x, -0.019, 0.135, 0.028, 0.033)]), c.SOCKS)
                else:
                    shin.tube(scaled([(x, 0.0, 0.39, 0.040, 0.045), *knee]), skin)
                    shin.tube(scaled(calf), c.DARK_SOCKS if look.socks == "dark" else c.SOCKS)
            else:
                x = side * 0.074
                self.pivots[f"leg_{name}"], self.pivots[f"shin_{name}"] = (x, 0, 0.88), (x, 0, 0.48)
                thigh.tube(scaled([(x, 0.0, 0.435, 0.020, 0.023), (x, 0.0, 0.450, 0.044, 0.050), (x, 0.0, 0.48, 0.0585, 0.067), (x * 0.99, 0.0, 0.66, 0.067, 0.080),
                                   (x * 0.96, -0.002, 0.80, 0.072, 0.094), (x * 0.94, -0.002, 0.88, 0.070, 0.092)]), c.BLACK_TROUSERS)
                shin.tube(scaled([(x, -0.012, 0.045, 0.048, 0.060), (x, -0.012, 0.10, 0.047, 0.058), (x, -0.008, 0.30, 0.053, 0.062), (x, 0.0, 0.48, 0.058, 0.0665),
                                  (x, 0.0, 0.510, 0.044, 0.050), (x, 0.0, 0.525, 0.020, 0.023)]), c.BLACK_TROUSERS)
            self.pivots[f"foot_{name}"] = (x, -0.014, ANKLE_M)
            self._shoe(self.meshes[f"foot_{name}"], x, 1.0 if self.girl else 1.12)

    def _shoe(self, mesh: Skin, x: float, size: float) -> None:
        """A black leather shoe."""
        def outline(height: float, shrink: float, flat_top: float = 0.0):
            row = []
            for k in range(20):
                turn = 2 * pi * k / 20
                long = 0.108 * cos(turn) + 0.020
                wide = (0.037 if long > 0 else 0.031) * (1 - 0.10 * (cos(turn) > 0.6))
                row.append((x - wide * shrink * size * sin(turn), long * shrink * size + (0.02 * (1 - shrink)), height + flat_top * max(0.0, -cos(turn))))
            return row

        rows = [outline(0.0, 0.97), outline(0.016, 1.0)]
        mesh.grid(rows, c.SOLE)
        mesh.flat(rows[0][::-1], c.SOLE)
        upper = [outline(0.016, 0.98), outline(0.034, 0.95), outline(0.048, 0.80, 0.014), outline(0.058, 0.52, 0.016)]
        mesh.grid(upper, c.SHOE)
        mesh.flat(upper[-1], c.SHOE)

    def _arms(self) -> None:
        b = self.build
        for side, name in ((-1, "arm_left"), (1, "arm_right")):
            mesh, lower = self.meshes[name], self.meshes["fore" + name]
            if self.girl:
                shoulder, elbow, wrist, cuff = (0.132 * b, 0.0, 1.278), (0.164 * b, -0.008, 1.045), (0.172 * b, 0.022, 0.835), 1.095
                thick = (0.029, 0.024, 0.018)
                sleeve = ((0.092, 1.322, 0.010), (0.108, 1.314, 0.026), (0.124, 1.294, 0.040), (0.140, 1.245, 0.050), (0.154, 1.165, 0.053), (0.163, 1.095, 0.050))
            else:
                shoulder, elbow, wrist, cuff = (0.172 * b, 0.0, 1.362), (0.206 * b, -0.008, 1.095), (0.214 * b, 0.024, 0.865), 1.135
                thick = (0.037, 0.031, 0.024)
                sleeve = ((0.112, 1.411, 0.012), (0.130, 1.403, 0.030), (0.150, 1.380, 0.046), (0.170, 1.325, 0.056), (0.192, 1.215, 0.060), (0.204, 1.135, 0.061))
            self.pivots[name] = (side * shoulder[0], shoulder[1], shoulder[2])
            self.pivots["fore" + name] = (side * elbow[0], elbow[1], elbow[2])

            def along(share: float, start=shoulder, end=elbow) -> Point:
                return tuple(p + (q - p) * share for p, q in zip(start, end))

            def tube(into: Skin, rings, sides: int) -> None:
                into.tube([(side * x, y, z, w * b, d * b) for x, y, z, w, d in rings], self.skin, sides)

            # Round where they meet at the elbow.
            (ex, ey, ez), r = elbow, thick[1]
            tube(mesh, [(ex, ey, ez - r * 0.95, r * 0.3, r * 0.3), (ex, ey, ez - r * 0.6, r * 0.78, r * 0.78), (ex, ey, ez, r, r), (*along(0.5), thick[0], thick[0])], 12)
            tube(lower, [(*along(1.0, elbow, wrist), thick[2], thick[2] * 0.9), (*along(0.45, elbow, wrist), r * 0.98, r), (ex, ey, ez, r * 0.99, r * 0.99),
                         (ex, ey, ez + r * 0.6, r * 0.78, r * 0.78), (ex, ey, ez + r * 0.95, r * 0.3, r * 0.3)], 12)
            cloth = [(x * b, 0.0 if z > cuff + 0.03 else -0.004, z, w, w * 1.04) for x, z, w in sleeve][::-1]
            mesh.tube([(side * x, y, z, w * b, d * b) for x, y, z, w, d in cloth], c.BLOUSE, 16)
            if self.girl:
                for low, high, out, color in ((cuff - 0.002, cuff + 0.036, 0.0015, c.SAILOR), (cuff + 0.006, cuff + 0.011, 0.0021, c.SAILOR_LINE),
                                              (cuff + 0.017, cuff + 0.022, 0.0021, c.SAILOR_LINE)):
                    rings = []
                    for z in (low, high):
                        x, w = between([(h, p, q) for p, h, q in sleeve[::-1]], z)
                        rings.append((side * x * b, -0.004, z, (w + out) * b, (w * 1.04 + out) * b))
                    mesh.tube(rings, color, 16, (out < 0.002, True))
            if self.look.watch and side < 0:
                (x, y, z), r = along(0.90, elbow, wrist), thick[2] * 1.14
                lower.tube([(side * x, y, z - 0.007, r * b, r * b), (side * x, y, z + 0.007, r * b, r * b)], c.WATCH, 12)
                out = side * (x + r * b)
                lower.box((out - 0.004, y - 0.012, z - 0.013), (out + 0.004, y + 0.012, z + 0.013), c.WATCH)
                lower.box((out - 0.005, y - 0.009, z - 0.010), (out + 0.002, y + 0.009, z + 0.010), c.DIAL)
            x, y, z = wrist
            size = 1.0 if self.girl else 1.15
            hand = [(0.006, 0.010, -0.098, 0.005, 0.010), (0.004, 0.010, -0.085, 0.009, 0.020), (0.002, 0.008, -0.050, 0.0125, 0.027), (0.0, 0.004, -0.018, 0.0135, 0.023), (0.0, 0.0, 0.004, 0.015, 0.016)]
            lower.tube([(side * (x - p * size), y + q * size, z + r * size, w * size, d * size) for p, q, r, w, d in hand], self.skin, 10)
            thumb = [(0.012, 0.034, -0.062, 0.004, 0.005), (0.010, 0.033, -0.048, 0.0065, 0.0075), (0.004, 0.020, -0.020, 0.008, 0.009)]
            lower.tube([(side * (x - p * size), y + q * size, z + r * size, w * size, d * size) for p, q, r, w, d in thumb], self.skin, 8)

    # --- the head ---------------------------------------------------------------

    def _on_head(self, turn: float, height: float, out: float = 0.0) -> Point:
        wide, front, back = self._head_size(height)
        y = cos(turn)
        deep = front if y > 0 else back
        return (-(wide + out) * sin(turn), FACE_FORWARD + (deep + out) * y, self.chin + height)

    def _on_face(self, x: float, height: float, out: float) -> Point:
        wide, front, _ = self._head_size(height)
        return (x, FACE_FORWARD + front * sqrt(max(0.0, 1 - (x / wide) ** 2)) + out, self.chin + height)

    def _head(self) -> None:
        mesh = self.meshes["head"]
        self.pivots["head"] = (0.0, 0.0, self.chin)
        heights = [row[0] for row in self.head_shape]
        heights = sorted({*heights, *((a + b) / 2 for a, b in zip(heights, heights[1:]))})
        rows = [[self._on_head(2 * pi * k / AROUND, z) for k in range(AROUND)] for z in heights]
        mesh.grid(rows, self.skin)
        # Its light nearly even, as drawn: the front's normals half forward.
        for index, (at, normal, color) in enumerate(mesh.rows):
            share = 0.75 * max(0.0, min(1.0, (at[1] - FACE_FORWARD) / 0.05 + 0.4))
            mesh.rows[index] = (at, _unit((normal[0] * (1 - share), normal[1] + share, normal[2] * (1 - share))), color)
        mesh.flat(rows[0][::-1], self.skin)
        for side in (-1, 1):  # ears
            mesh.ball((side * 0.081, FACE_FORWARD - 0.010, self.chin + 0.088), (0.009, 0.015, 0.024), self.skin)
            if self.look.earrings:
                mesh.ball((side * 0.089, FACE_FORWARD - 0.008, self.chin + 0.062), (0.0045, 0.0045, 0.0075), c.EARRING, 8)

    def _patch(self, points, layer: int, color: Rgb) -> None:
        """A flat shape on the face: ``points`` (x, height), any way round;
        from its middle out, so it follows the face."""
        out = 0.0007 + layer * FACE_LAYER
        (ax, az), (bx, bz), (cx, cz) = points[0], points[len(points) // 3], points[2 * len(points) // 3]
        if (bx - ax) * (cz - az) - (bz - az) * (cx - ax) > 0:
            points = points[::-1]
        x = sum(p[0] for p in points) / len(points)
        z = sum(p[1] for p in points) / len(points)
        mesh = self.meshes["head"]
        rings = [
            [mesh.corner(self._on_face(x + (px - x) * share, z + (pz - z) * share, out), (0, 1, 0), color) for px, pz in points]
            for share in (0.0, 0.5, 1.0)
        ]
        for inner, outer in zip(rings, rings[1:]):
            for k in range(len(points)):
                n = (k + 1) % len(points)
                mesh.triangles += [(inner[k], outer[k], outer[n]), (inner[k], outer[n], inner[n])]

    def _stroke(self, points, widths, layer: int, color: Rgb) -> None:
        """A line through ``points``, as thick as ``widths`` at each."""
        over = [(x, z + w / 2) for (x, z), w in zip(points, widths)]
        under = [(x, z - w / 2) for (x, z), w in zip(points, widths)]
        for k in range(len(points) - 1):
            self._patch([over[k], over[k + 1], under[k + 1], under[k]], layer, color)

    def _face(self) -> None:
        look, girl = self.look, self.girl
        eye_x, eye_z = (0.0365, 0.080) if girl else (0.0350, 0.090)
        half, tall = (0.0180, 0.0185) if girl else (0.0155, 0.0110)
        tall *= look.eyes
        iris = c.EYES[look.eye_color]
        brow = mixed(self.hair, (40, 34, 36), 0.35)
        for side in (-1, 1):
            def oval(cx, cz, w, h, count=14, cut=1.0):
                return [(side * (eye_x + cx + w * cos(2 * pi * k / count)), eye_z + cz + min(cut * h, h * sin(2 * pi * k / count))) for k in range(count)]

            self._patch(oval(0, 0, half, tall, cut=0.82), 1, c.EYE_WHITE)
            wide = half * (0.72 if girl else 0.60)
            self._patch(oval(-0.0015, 0, wide, tall * 1.0, cut=0.82), 2, mixed(iris, (255, 255, 255), 0.22))
            self._patch(oval(-0.0015, tall * 0.18, wide * 0.97, tall * 0.80, cut=0.80), 3, iris)
            self._patch(oval(-0.0015, 0, wide * 0.42, tall * 0.46), 4, mixed(iris, (0, 0, 0), 0.6))
            self._patch(oval(-0.0015 - side * 0.0035, tall * 0.42, wide * 0.30, tall * 0.24, 8), 5, c.EYE_SHINE)
            # The upper lid's line, thicker and longer outside.
            lid = [(-1.02, 0.28), (-0.6, 0.74), (0.0, 0.93), (0.6, 0.82), (1.05, 0.36), (1.22, 0.16 if girl else 0.30)]
            thick = (0.0015, 0.0032, 0.0040, 0.0046, 0.0044, 0.0012) if girl else (0.0012, 0.0022, 0.0028, 0.0030, 0.0026, 0.0008)
            self._stroke([(side * (eye_x + half * p), eye_z + tall * q) for p, q in lid], thick, 6, c.LASHES)
            self._stroke([(side * (eye_x + half * p), eye_z - tall * q) for p, q in ((-0.35, 0.99), (0.25, 1.02), (0.8, 0.72))], (0.0006, 0.0012, 0.0008), 6, mixed(self.skin, c.LASHES, 0.6))
            lift = eye_z + (0.031 if girl else 0.026)
            thin = 0.0026 if girl else 0.0046
            slope = look.brows
            self._stroke([(side * (eye_x - 0.017), lift - 0.003 * slope), (side * eye_x, lift + 0.003), (side * (eye_x + 0.019), lift - 0.001 + 0.003 * slope)], (thin, thin, thin * 0.35), 1, brow)
            if girl and not look.mask:
                cheek = [(side * (eye_x + 0.010 + 0.013 * cos(2 * pi * k / 12)), eye_z - 0.034 + 0.0065 * sin(2 * pi * k / 12)) for k in range(12)]
                self._patch(cheek, 0, mixed(self.skin, c.BLUSH, 0.42))
        if look.glasses:
            self._glasses(eye_x, eye_z)
        if look.mask:
            self._mask()
            return
        shade = mixed(self.skin, (150, 84, 70), 0.42)
        self._stroke([(0.0012, 0.0555), (-0.0016, 0.0520)], (0.0030, 0.0024), 1, shade)
        mouth = 0.029 if girl else 0.031
        wide = 0.0115 if girl else 0.0150
        curve = 0.0024 * look.smile
        self._stroke([(-wide, mouth + curve), (-wide * 0.45, mouth), (wide * 0.45, mouth), (wide, mouth + curve)], (0.0007, 0.0017, 0.0017, 0.0007), 1, mixed(c.LIPS, c.LASHES, 0.35))

    def _mask(self) -> None:
        """Over the nose and the chin, its strings round the ears."""
        mesh = self.meshes["head"]
        rows = []
        for height, reach, out in ((-0.004, 0.80, 0.004), (0.004, 0.95, 0.007), (0.020, 1.10, 0.010), (0.036, 1.12, 0.012), (0.050, 1.00, 0.010), (0.060, 0.78, 0.004)):
            rows.append([self._on_head(reach * (k / 6 - 1), height, out) for k in range(13)])
        mesh.grid(rows, lambda row, k: c.MASK if row % 2 else mixed(c.MASK, (150, 170, 190), 0.16), closed=False)
        for side in (-1, 1):
            ear = (side * 0.086, FACE_FORWARD - 0.004, self.chin + 0.082)
            for row, k in ((1, 0), (4, 0)):
                mesh.limb(rows[row][0 if side > 0 else -1], ear, 0.0014, c.MASK)

    def _glasses(self, eye_x: float, eye_z: float) -> None:
        mesh = self.meshes["head"]
        front = self._on_face(0.02, eye_z, 0.0)[1] + 0.012
        wide, tall = 0.0265, 0.0195
        for side in (-1, 1):
            ring = [(abs(cos(2 * pi * k / 20)) ** 0.6 * (1 if cos(2 * pi * k / 20) >= 0 else -1), abs(sin(2 * pi * k / 20)) ** 0.6 * (1 if sin(2 * pi * k / 20) >= 0 else -1)) for k in range(20)]
            for k in range(20):
                (p, q), (r, s) = ring[k], ring[(k + 1) % 20]
                corners = []
                for u, v, grow in ((p, q, 1.0), (r, s, 1.0), (r, s, 0.86), (p, q, 0.86)):
                    x = side * (eye_x + 0.0005) + u * wide * grow
                    corners.append((x, front - 5.0 * max(0.0, abs(x) - 0.02) ** 2, self.chin + eye_z + v * tall * grow))
                mesh.flat(corners, c.GLASSES)
                mesh.flat(corners[::-1], c.GLASSES)
            end = side * (eye_x + wide)
            z = self.chin + eye_z + 0.006
            mesh.limb((end, front - 0.009, z), (side * 0.084, FACE_FORWARD - 0.006, z + 0.002), 0.0018, c.GLASSES)
        mesh.limb((-0.0105, front, self.chin + eye_z + 0.004), (0.0105, front, self.chin + eye_z + 0.004), 0.0018, c.GLASSES)

    # --- the hair ---------------------------------------------------------------

    def _hair(self) -> None:
        look, mesh = self.look, self.meshes["head"]
        _STYLES[look.style](self)
        if look.tuft:
            top = self.chin + self.head_shape[-1][0] + self.volume
            self.spike((0.004, -0.004, top - 0.012), (0.012, 0.004, top + 0.018), (0.034, 0.030, top + 0.022), 0.008)
        if look.clip is not None:
            crossed = look.clip % 2
            for height, rise in ((0.128, 0.010), (0.143, -0.008 if crossed else 0.010)):
                mesh.limb(self._on_hair(-0.98, height, 0.010), self._on_hair(-0.62, height + rise, 0.010), 0.0042, c.CLIPS[look.clip])
        if look.band is not None:
            self._band(c.CLIPS[look.band])
        if look.style in ("buzz", "curly_crop"):
            return  # too short to shine
        # A shine: one thin band over the brow, narrowing to both ends, its
        # lower edge in points.
        light = mixed(self.hair, (255, 255, 255), 0.16)
        mesh, middle, count = self.meshes["head"], self.head_shape[-1][0] * (0.88 if self.look.style in ("parted_boy", "middle_part") or (self.girl and look.fringe == "middle") else 0.80), 24
        upper, lower = [], []
        for k in range(count + 1):
            share = 2 * k / count - 1
            turn, full = -0.12 + 0.62 * share, 1 - share * share
            upper.append(self._on_hair(turn, middle + 0.005 * full, 0.0065))
            lower.append(self._on_hair(turn, middle - (0.009 if k % 4 == 2 else 0.003) * full, 0.0065))
        mesh.grid([lower, upper], light, closed=False, both=True)

    def _band(self, color: Rgb) -> None:
        """Over the crown from behind one ear to the other."""
        top, rows = self.head_shape[-1][0] + self.volume, [[], []]
        for k in range(17):
            a = pi * (k / 16 - 0.5)
            wide, _, _ = self._head_size(0.13)
            x, z = (wide + self.volume + 0.007) * sin(a), 0.085 + (top + 0.008 - 0.085) * cos(a) ** 0.75
            for row, y in zip(rows, (0.026, 0.011)):
                row.append((x, y + FACE_FORWARD * 0.5, self.chin + z))
        self.meshes["head"].grid(rows, color, closed=False, both=True)

    def spike(self, root: Point, middle: Point, tip: Point, radius: float, color: Rgb | None = None) -> None:
        """A pointed lock from ``root`` by ``middle`` to ``tip``."""
        mesh, color = self.meshes["head"], color or self.hair
        along = _unit([b - a for a, b in zip(root, tip)])
        side = _cross((0, 0, 0), along, (0, 0, 1))
        side = _unit(side if hypot(side[0], side[1]) > 0.1 else (1, 0, 0))
        over = _cross((0, 0, 0), side, along)
        rows = []
        for at, r in ((root, radius), (middle, radius * 0.85), (tip, radius * 0.04)):
            rows.append([tuple(at[i] + r * (cos(2 * pi * k / 6) * side[i] + 0.6 * sin(2 * pi * k / 6) * over[i]) for i in range(3)) for k in range(6)])
        mesh.grid(rows, color)

    def toned(self, share: float, lock: int, locks: int) -> Rgb:
        """The hair's color ``share`` of the way up to the crown, in lock
        number ``lock`` of ``locks`` round the head (0: the front)."""
        look = self.look
        if look.tone == "plain":
            return self.hair
        second = c.HAIRS[look.second]
        if look.tone == "roots":
            return second if share > (0.84, 0.91, 0.80)[lock % 3] else self.hair
        if look.tone == "ends":
            return mixed(second, self.hair, max(0.0, min(1.0, (share - 0.20) / 0.35)))
        return second if lock in (2, 3, locks - 3, locks // 2 - 1) else self.hair

    def _on_hair(self, turn: float, height: float, out: float = 0.0) -> Point:
        top = self.head_shape[-1][0]
        share = max(0.0, min(1.0, height / top))
        return self._lifted(self._on_head(turn, height, self.volume + out), share)

    def _lifted(self, at: Point, share: float) -> Point:
        return (at[0], at[1], at[2] + self.volume * max(0.0, share - 0.5) * 2)

    def locks(self, ends, count: int, jag: float, flare: float = 0.0, ridge: float = 0.0045, wave: float = 0.0) -> None:
        """Hair from the crown down all round: ``ends(turn)`` (0 the front):
        the height over the chin it falls to (below it: hanging free). In
        ``count`` locks, each bulging a little and coming to a point ``jag``
        lower in its middle; ``wave``: how far they curl in and out."""
        mesh, per, levels = self.meshes["head"], 4, 16 if wave else 11
        columns = count * per
        top = self.head_shape[-1][0]
        grid, tints = [[] for _ in range(levels + 1)], [[] for _ in range(levels + 1)]
        bottom = min(0.02, min(ends(2 * pi * k / columns) for k in range(0, columns, 3)))
        def part(first: int) -> None:
            for k in range(first, min(columns, first + 16)):
                turn = 2 * pi * k / columns
                middle = 1 - abs((k % per) / per * 2 - 1)  # 0 at a lock's sides, 1 in its middle
                own = 0.75 + 0.5 * ((k // per * 7 + 3) % 5) / 4  # no two beside each other alike
                low = ends(turn) - jag * own * (middle - 0.5)
                for level in range(levels + 1):
                    height = low + (top - low) * (level / levels) ** 0.82
                    down = 1 - level / levels
                    out = ridge * middle * min(1.0, down * 2.2) + flare * down * down
                    if wave:
                        out += wave * sin(height * 105 + 1.9 * (k // per)) * min(1.0, down * 3)
                    if height >= 0.095:
                        at = self._on_hair(turn, height, out)
                    else:  # past the head's widest it hangs straight, a little in
                        at = self._on_hair(turn, 0.095, out)
                        fall = 0.095 - height
                        pull = 1 - min(0.22, fall * 0.55) * (1 if fall > 0.05 else fall / 0.05)
                        at = (at[0] * pull, FACE_FORWARD + (at[1] - FACE_FORWARD) * pull, self.chin + height)
                        if _side(turn) > 1.9 and height < 0.02:  # down the back, not through it
                            size = HEAD_SIZE[self.look.gender]
                            _, deep = self._size(self.chin + height * size)
                            at = (at[0], min(at[1], -(deep * self.build + 0.020) / size), at[2])
                    grid[level].append(at)
                    color = self.toned((height - bottom) / (top - bottom), (k + per // 2) // per % count, count)
                    tints[level].append(mixed(color, (20, 14, 24), 0.08 * (2 - level) / 2) if level < 2 else color)

        # (In steps of their own: all of it at once takes too long.)
        self._steps[:0] = [
            *(lambda first=first: part(first) for first in range(0, columns, 16)),
            lambda: mesh.grid(grid, lambda row, k: tints[row][k], both=True),
            lambda: mesh.flat(grid[-1], tints[-1][0]),  # the crown, seen from above
        ]


def _line(rows, at: float) -> float:
    """``rows`` ((where, value), ...) read at ``at``, straight between."""
    for (a, low), (b, high) in zip(rows, rows[1:]):
        if at <= b:
            return low + (high - low) * max(0.0, at - a) / (b - a)
    return rows[-1][1]


# --- the hair's styles ------------------------------------------------------------


def _side(turn: float) -> float:
    """How far from the front (0) to the back (pi)."""
    return abs((turn + pi) % (2 * pi) - pi)


def _fringe(look: Look, turn: float) -> float:
    """How low a girl's fringe comes at ``turn`` (over the brow)."""
    signed = (turn + pi) % (2 * pi) - pi
    if look.fringe == "parted":
        low = 0.106 + 0.052 * max(0.0, 1 - abs(signed - 0.12) / 0.26)
    elif look.fringe == "swept":
        low = 0.106 + 0.036 * max(0.0, min(1.0, (signed + 0.2) / 0.75))
    elif look.fringe == "middle":  # off the forehead, to both sides
        low = 0.186 - 0.104 * min(1.0, abs(signed) / 0.66) ** 0.8
    elif look.fringe == "point":  # one long lock between the eyes
        low = 0.116 - 0.050 * max(0.0, 1 - abs(signed - 0.04) / 0.17)
    elif look.fringe == "one_eye":
        low = 0.060 if signed < -0.02 else 0.112 + 0.045 * max(0.0, 1 - abs(signed - 0.16) / 0.2)
    else:
        low = 0.112
    return low - (0.012 if look.long_fringe and look.fringe != "one_eye" else 0.0)


def _tie(figure: Figure, at: Point, size: float) -> None:
    """What holds a bunch of hair: a band in the grade's color, or a bow."""
    mesh, bow = figure.meshes["head"], figure.look.bow
    if bow is None or size < 0.012:
        mesh.ball(at, (size, size * 0.8, size * 0.8), c.GRADES[figure.look.grade], 8)
        return
    color, (x, y, z) = c.CLIPS[bow], at
    out = -1 if y < 0 else 1
    mesh.ball((x, y + out * 0.012, z), (size * 0.5, size * 0.5, size * 0.6), color, 8)
    for side in (-1, 1):  # its loops, and two ends
        mesh.tube([(x + side * 0.024, y + out * 0.012, z - 0.016, 0.004, 0.004), (x + side * 0.027, y + out * 0.012, z, 0.018, 0.006), (x + side * 0.026, y + out * 0.012, z + 0.020, 0.013, 0.005),
                   (x + side * 0.026, y + out * 0.012, z + 0.024, 0.004, 0.003)], color, 8)
        figure.spike((x + side * 0.004, y + out * 0.012, z - 0.004), (x + side * 0.012, y + out * 0.014, z - 0.026), (x + side * 0.017, y + out * 0.014, z - 0.046), 0.008, color)


def _tail(figure: Figure, rings, sides: int = 9) -> None:
    """A bunch of hair hanging: ``rings`` from its tip up, (x, y, height
    over the chin, half width, half depth)."""
    look, count = figure.look, len(rings)
    color = figure.hair
    if look.tone == "ends":
        def color(row: int, k: int) -> Rgb:
            return mixed(c.HAIRS[look.second], figure.hair, min(1.0, row / (count - 1) * 1.6))
    elif look.tone == "streaks":
        def color(row: int, k: int) -> Rgb:
            return c.HAIRS[look.second] if k in (2, 3) else figure.hair
    figure.meshes["head"].tube([(x, y, figure.chin + z, w, d) for x, y, z, w, d in rings], color, sides)


def _clear_of_back(figure: Figure, height: float, gap: float) -> float:
    """Where (y) something ``gap`` thick hangs down the back at ``height``."""
    size = HEAD_SIZE[figure.look.gender]
    _, deep = figure._size(figure.chin + height * size)
    return -(deep * figure.build + gap) / size


def _short_girl(figure: Figure) -> None:
    """Short: over the ears' tops, close at the nape."""
    def ends(turn: float) -> float:
        side = _side(turn)
        if side < 0.66:
            return _fringe(figure.look, turn)
        if side < 1.15:
            return 0.052
        if side < 1.7:
            return 0.072
        return 0.026

    figure.locks(ends, 19, 0.030, flare=0.004, ridge=0.006)


def _bob(figure: Figure) -> None:
    """To the chin all round, turned in a little."""
    def ends(turn: float) -> float:
        side = _side(turn)
        return _fringe(figure.look, turn) if side < 0.70 else -0.006 - 0.010 * min(1.0, (side - 0.70) / 1.2)

    figure.locks(ends, 22, 0.012, flare=-0.002)


def _long(figure: Figure, sides: float = -0.045, back: float = -0.19, **kinds) -> None:
    """Down the back; ``sides``: the two locks before the ears."""
    def ends(turn: float) -> float:
        side = _side(turn)
        if side < 0.72:
            return _fringe(figure.look, turn)
        if side < 1.18:
            return sides
        share = max(0.0, min(1.0, (side - 1.75) / 0.6))
        return -0.01 + (back + 0.01) * share * share * (3 - 2 * share)

    figure.locks(ends, 22, **({"jag": 0.022} | kinds))


def _long_straight(figure: Figure) -> None:
    _long(figure)


def _long_wavy(figure: Figure) -> None:
    _long(figure, back=-0.17, jag=0.030, flare=0.006, ridge=0.007, wave=0.0055)


def _hime(figure: Figure) -> None:
    """Cut straight: the locks beside the face at the cheek, the back long."""
    _long(figure, sides=0.012, back=-0.215, jag=0.004)


def _half_up(figure: Figure) -> None:
    """Long, its upper half tied at the back."""
    _long(figure, sides=-0.020)
    back = FACE_FORWARD - 0.108
    _tie(figure, (0, back, figure.chin + 0.130), 0.016)
    _tail(figure, [(0, back - 0.006, 0.010, 0.002, 0.002), (0, back - 0.010, 0.045, 0.017, 0.009), (0, back - 0.010, 0.090, 0.022, 0.012), (0, back - 0.004, 0.130, 0.012, 0.009)])


def _medium(figure: Figure) -> None:
    """To the shoulders, loose, its ends turned out."""
    def ends(turn: float) -> float:
        side = _side(turn)
        if side < 0.68:
            return _fringe(figure.look, turn)
        return -0.022 if side < 1.2 else -0.040

    figure.locks(ends, 18, 0.040, flare=0.013, ridge=0.009)
    for turn in (1.25, 1.75, 2.3, -1.2, -1.7, -2.4):
        x, y, z = figure._on_hair(turn, 0.095, 0.004)
        out = (-sin(turn), cos(turn))
        figure.spike((x, y, figure.chin + 0.020), (x + 0.010 * out[0], y + 0.010 * out[1], figure.chin - 0.012), (x + 0.032 * out[0], y + 0.026 * out[1], figure.chin - 0.030), 0.012, figure.toned(0.0, 1, 18))


def _pixie(figure: Figure) -> None:
    """Short as a boy's, the ears free."""
    def ends(turn: float) -> float:
        side = _side(turn)
        if side < 0.80:
            return _fringe(figure.look, turn) + 0.006
        if side < 1.22:
            return 0.066
        return 0.112 if side < 1.75 else 0.046

    figure.locks(ends, 19, 0.026, flare=0.003, ridge=0.006)


def _gathered(figure: Figure, nape: float = 0.052, sides: float = 0.006) -> None:
    """The hair drawn back off the neck; ``sides``: how low the loose locks
    beside the face come."""
    def ends(turn: float) -> float:
        side = _side(turn)
        if side < 0.62:
            return _fringe(figure.look, turn)
        if side < 0.98:
            return sides
        return 0.105 if side < 1.6 else nape

    figure.locks(ends, 20, 0.022)


def _ponytail(figure: Figure) -> None:
    """Gathered high at the back."""
    _gathered(figure)
    back = FACE_FORWARD - 0.098
    _tie(figure, (0, back - 0.004, figure.chin + 0.170), 0.019)
    _tail(figure, [(0, back + y, 0.170 + z, w, d) for y, z, w, d in (
        (-0.020, -0.235, 0.002, 0.002), (-0.018, -0.200, 0.016, 0.010), (-0.018, -0.13, 0.030, 0.019), (-0.020, -0.06, 0.033, 0.022),
        (-0.018, -0.01, 0.026, 0.020), (-0.008, 0.018, 0.014, 0.012))])


def _low_ponytail(figure: Figure) -> None:
    """Gathered at the nape, down the back."""
    _gathered(figure, nape=0.030)
    _tie(figure, (0, -0.078, figure.chin + 0.024), 0.017)
    _tail(figure, [(0, min(-0.082, _clear_of_back(figure, z, 0.026)), z, w, d) for z, w, d in (
        (-0.215, 0.002, 0.002), (-0.180, 0.017, 0.010), (-0.120, 0.027, 0.015), (-0.060, 0.028, 0.016), (-0.010, 0.022, 0.015), (0.022, 0.013, 0.011))])


def _twin_tails(figure: Figure) -> None:
    """Two bunches, high behind the ears."""
    _gathered(figure, nape=0.044)
    for side in (-1, 1):
        _tie(figure, (side * 0.088, -0.022, figure.chin + 0.150), 0.015)
        _tail(figure, [(side * x, y, z, w, d) for x, y, z, w, d in (
            (0.128, -0.052, -0.070, 0.002, 0.002), (0.130, -0.048, -0.035, 0.013, 0.013), (0.130, -0.042, 0.030, 0.021, 0.022), (0.124, -0.034, 0.090, 0.023, 0.024),
            (0.110, -0.026, 0.140, 0.018, 0.019), (0.096, -0.022, 0.160, 0.010, 0.011))])


def _side_ponytail(figure: Figure) -> None:
    """One bunch, high on one side."""
    _gathered(figure, nape=0.044)
    _tie(figure, (0.090, -0.030, figure.chin + 0.148), 0.017)
    _tail(figure, [(x, y, z, w, d) for x, y, z, w, d in (
        (0.122, -0.066, -0.095, 0.002, 0.002), (0.128, -0.064, -0.055, 0.017, 0.016), (0.130, -0.056, 0.015, 0.026, 0.026), (0.126, -0.046, 0.085, 0.028, 0.028),
        (0.112, -0.036, 0.138, 0.021, 0.022), (0.097, -0.030, 0.160, 0.011, 0.012))])


def _drills(figure: Figure) -> None:
    """Two bunches in tight curls."""
    _gathered(figure, nape=0.044, sides=0.020)
    for side in (-1, 1):
        _tie(figure, (side * 0.088, -0.016, figure.chin + 0.150), 0.015)
        rings = []
        for k in range(17):
            z, down = 0.155 - 0.0145 * k, k / 16
            wide = (0.021 if k % 2 else 0.014) * (1.0 if down < 0.75 else 1.0 - 2.6 * (down - 0.75)) * (0.7 if k == 0 else 1.0)
            rings.append((side * (0.102 + 0.026 * min(1.0, down * 4)), -0.020 - 0.030 * down, z, max(0.003, wide), max(0.003, wide)))
        _tail(figure, rings[::-1], 10)


def _braids(figure: Figure) -> None:
    """Two plaits from behind the ears, over the collar in front."""
    _gathered(figure, nape=0.036, sides=0.030)
    mesh, size = figure.meshes["head"], HEAD_SIZE[figure.look.gender]
    count = 8
    for side in (-1, 1):
        for k in range(count):
            z = 0.018 - 0.024 * k
            x = 0.080 - 0.0012 * k
            over = figure._on_trunk(min(x * size, 0.9 * figure._size(figure.chin + z * size)[0] * figure.build), figure.chin + z * size, 0.026)[1] / size
            y = min(0.006 + 0.020 * k, over) if z > -0.06 else over
            thick = 1.0 - 0.035 * k
            mesh.ball((side * x + 0.0035 * (-1) ** k, y, figure.chin + z), (0.0165 * thick, 0.0135 * thick, 0.0165), figure.hair, 8)
        z -= 0.018
        _tie(figure, (side * x, y, figure.chin + z), 0.0105)
        _tail(figure, [(side * x, y, z - 0.034, 0.002, 0.002), (side * x, y, z - 0.018, 0.011, 0.009), (side * x, y, z, 0.007, 0.006)], 8)


def _bun(figure: Figure) -> None:
    """Rolled up at the back of the crown."""
    _gathered(figure, nape=0.050, sides=0.040)
    at = (0, -0.076, figure.chin + 0.186)
    figure.meshes["head"].ball(at, (0.037, 0.031, 0.034), figure.hair, 12)
    figure.meshes["head"].tube([(0, at[1] + 0.012, at[2] - 0.030, 0.030, 0.026), (0, at[1] + 0.010, at[2] - 0.018, 0.0375, 0.033), (0, at[1] + 0.008, at[2] - 0.010, 0.036, 0.032)],
                               c.GRADES[figure.look.grade], 12, (False, False))


def _boys(figure: Figure, front, sides: float = 0.098, ears: float = 0.112, nape: float = 0.045, count: int = 17, jag: float = 0.034, **bulge) -> None:
    """A boy's hair: ``front(signed turn)`` over the brow (lower if his
    fringe is long), then before the ears, over them, at the nape."""
    low = 0.016 if figure.look.long_fringe else 0.0

    def ends(turn: float) -> float:
        side = _side(turn)
        if side < 0.90:
            return front((turn + pi) % (2 * pi) - pi) - low
        if side < 1.15:
            return sides
        return ears if side < 1.75 else nape

    figure.locks(ends, count, jag, **bulge)


def _short_boy(figure: Figure) -> None:
    """A fringe in loose points, short over the ears and the nape."""
    _boys(figure, lambda turn: 0.128 + 0.010 * sin(5 * turn), flare=0.004, ridge=0.006)


def _parted_boy(figure: Figure) -> None:
    """Neat: parted on one side, off the brow, short at the sides."""
    _boys(figure, lambda turn: 0.182 - 0.062 * min(1.0, abs(turn - 0.38) / 0.75) ** 0.6, 0.090, 0.116, 0.048, jag=0.016, flare=0.003, ridge=0.005)


def _middle_part(figure: Figure) -> None:
    """Parted in the middle, falling to both cheekbones."""
    _boys(figure, lambda turn: 0.184 - 0.094 * min(1.0, abs(turn) / 0.80) ** 0.75, 0.070, 0.098, 0.034, jag=0.020, flare=0.005, ridge=0.006)


def _fluffy(figure: Figure) -> None:
    """Thick and loose, standing off the head."""
    _boys(figure, lambda turn: 0.122 + 0.012 * sin(4 * turn + 1), 0.082, 0.096, 0.030, count=14, jag=0.040, flare=0.007, ridge=0.011)


def _wavy(figure: Figure) -> None:
    """A little curly."""
    _boys(figure, lambda turn: 0.130 + 0.010 * sin(6 * turn), 0.092, 0.102, 0.036, count=15, jag=0.026, flare=0.004, ridge=0.007, wave=0.0055)


def _spiky(figure: Figure) -> None:
    """Short, its locks standing up and out on the crown."""
    _boys(figure, lambda turn: 0.130 + 0.012 * sin(7 * turn + 0.6), 0.094, 0.110, 0.046, count=15, jag=0.044, flare=0.005, ridge=0.009)
    top = figure.chin + figure.head_shape[-1][0] + figure.volume
    for count, low, high, reach in ((9, 0.160, 0.026, 0.010), (8, 0.184, 0.024, 0.006), (5, 0.202, 0.020, 0.002)):
        for k in range(count):
            turn = 2 * pi * (k + 0.35) / count + low * 40
            x, y, z = figure._on_hair(turn, low, -0.006)
            out = (-sin(turn) * reach, cos(turn) * reach)
            tip = (x + out[0] + 0.006, y + out[1] - 0.010, min(top + 0.012, z + high * (0.8 + 0.2 * (k % 2))))
            figure.spike((x, y, z - 0.012), (x + out[0] * 0.6, y + out[1] * 0.6, z + high * 0.45), tip, 0.015,
                         figure.toned((low + 0.02) / figure.head_shape[-1][0], k, count))


def _sweep(figure: Figure) -> None:
    """Combed across the brow, neat at the sides."""
    _boys(figure, lambda turn: 0.112 + 0.050 * max(0.0, min(1.0, (turn + 0.35) / 1.1)), 0.092, 0.114, 0.050, jag=0.018, flare=0.003, ridge=0.005)


def _one_eye(figure: Figure) -> None:
    """Long on one side, over an eye."""
    _boys(figure, lambda turn: 0.070 if turn < -0.04 else 0.120 + 0.044 * max(0.0, 1 - abs(turn - 0.14) / 0.2), 0.056, 0.076, 0.016, jag=0.036, flare=0.006, ridge=0.008)


def _curly_crop(figure: Figure) -> None:
    """Short tight curls."""
    _boys(figure, lambda turn: 0.160 - 0.014 * abs(turn) ** 2, 0.112, 0.122, 0.060, count=26, jag=0.008, ridge=0.004, wave=0.0040)


def _buzz(figure: Figure) -> None:
    """Cropped close all over."""
    _boys(figure, lambda turn: 0.176 - 0.020 * abs(turn) ** 3, 0.112, 0.124, 0.056, count=24, jag=0.003, ridge=0.0008)


_STYLES = {
    "short_girl": _short_girl,
    "bob": _bob,
    "medium": _medium,
    "long_straight": _long_straight,
    "long_wavy": _long_wavy,
    "hime": _hime,
    "half_up": _half_up,
    "ponytail": _ponytail,
    "side_ponytail": _side_ponytail,
    "low_ponytail": _low_ponytail,
    "twin_tails": _twin_tails,
    "drills": _drills,
    "braids": _braids,
    "bun": _bun,
    "pixie": _pixie,
    "buzz": _buzz,
    "curly_crop": _curly_crop,
    "short_boy": _short_boy,
    "spiky": _spiky,
    "parted_boy": _parted_boy,
    "middle_part": _middle_part,
    "sweep": _sweep,
    "one_eye": _one_eye,
    "fluffy": _fluffy,
    "wavy": _wavy,
}
