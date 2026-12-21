"""G4-1: how urgent it is, drawn as a large intestine (the user's pictures:
the shape of a cartoon colon, a little lopsided, in a deeper rose pink)
that water-blue slime fills, from the caecum on along the gut. G4-2 (the
user, to keep the player on edge): it is not the true urgency: at 0% the
slime is already up to the bend from the transverse to the descending
colon (``FLEXURE``), and goes on from there; as the urgency falls (a
while's going) it goes back again. The true urgency is in the developer
tools (debug3d).

G4-3 (the user): the gut moves.
- It squeezes the slime on (``Peristalsis``): one pouch swells and
  shrinks again as the next one swells, a wave from the caecum to the
  rectum; a new one can start before the last is through (a bad cramp).
  G4-6: when, the felt urgency says (``ColonView.squeeze``: its waves).
- The anus is a ring of muscle (``Sphincter``). G4-6 (the user): from 97%
  it opens, all the way in OPEN_S (1 s); the slime is through the anal
  canal by 100%, and over 100% it comes on out of the anus as one strand
  as wide as it is there (``DROP_PX`` at most; G4-6.1), going back in as
  it falls again.
- The slime is as wide as the gut round it (SLIME_FILL of it), fatter in
  the pouches, thinner between them and in the anal canal.
- Running, the whole of it buzzes as a phone does (``Shake``), on its
  own, the wave or no wave; G4-7: an omen (a cramp coming), it trembles a
  little in bursts (``Tremble``), running or not: what is on the screen asks ``ColonView.to_screen`` where the gut
  is, never GUT_AT.

The gut is a line through the screen (``PATH``, px in a box ``SIZE``
across, the caecum at the bottom left) with a half-width along it
(``WIDTHS``), bulging in pouches (``POUCH_PX`` long). Everything that
works out a shape is here and plain Python (``GutShape``, ``pose``); the
drawing (``ColonView``) is built once and only moves its corners after.
It does not tell a while's urgency from the lasting kind, nor change at
80% (the user: the player is not to know).
"""

from __future__ import annotations

from array import array
from bisect import bisect_left
from dataclasses import dataclass
from functools import lru_cache
from math import atan2, ceil, cos, hypot, inf, pi, sin

SIZE = (120, 148)  # px across and down the box the gut is drawn in (and the slime out of it)
# Through the middle of the gut, from the caecum (bottom left) up the
# ascending colon, across (sagging a little), down the descending colon
# and in by the sigmoid to the rectum at the bottom, and its thin anal
# canal (the last CANAL_PX).
PATH = (
    (25, 101), (21, 84), (18, 62), (19, 40), (25, 25), (38, 18), (52, 24),
    (66, 25), (80, 16), (95, 13), (103, 24), (102, 46), (101, 68), (98, 86),
    (86, 96), (70, 94), (59, 99), (57, 109), (58, 118), (58, 125), (58, 132),
)
CANAL_PX, NECK_PX, CANAL_HALF = 14.0, 5.0, 3.2  # the anal canal: long, narrowing over, half-width (shut)
FLEXURE = (103, 24)  # G4-2: on PATH, where the slime is at 0%
# The half-width (px) as far along the path to the canal (0 to 1): the
# caecum stout, the descending colon and the sigmoid slimmer, the rectum
# fuller again.
WIDTHS = ((0.0, 12.0), (0.08, 10.5), (0.35, 9.5), (0.55, 9.0), (0.75, 8.0), (0.88, 7.5), (0.95, 8.5), (1.0, 8.0))
POUCH_PX = 15.0  # each pouch along the gut
POUCH = 0.2  # how far a pouch bulges past the half-width (of it)
SMOOTH_FROM = 0.92  # (along) the rectum has no pouches
APPENDIX = ((13, 104), (9, 110), (8, 116))  # hangs from the caecum
APPENDIX_PX = 3.0  # its half-width
RIM_PX = 2.6  # the dark edge round the gut
STEP_PX = 1.5  # between the points along the gut
FILL_STEPS = 240  # the slime moves on in steps this fine (Hud.fill)
TURN_SPAN, ROOM = 3, 0.7  # G4-3: (GutShape.room) points each way the turn is measured over

# G4-3: the wave: each pouch swells (at most SWELL wider than it is) and
# shrinks again in POUCH_S, the next starting LAG_S after it.
POUCH_S, LAG_S, SWELL = 0.3, 0.15, 0.35  # (G4-3.1: twice as fast)
WAVE_EVERY_S = 8.0  # (G4-3; G4-6: the game says when instead, every_s=None)
# The anus: open, the canal this wide (half, px); G4-6 (the user): it
# opens from OPEN_AT (the fill: 97%) on, all the way in OPEN_S, and shuts
# again below it; the slime comes to the canal at OPEN_AT and is through
# it at 1.
OPEN_HALF, OPEN_S, OPEN_AT = 6.0, 1.0, 0.97
# G4-6 (the user): over 100% the slime comes out of the anus, DROP_PX out
# at MOST_FILL (felt_urgency's most, 105%); G4-6.1 (the user): one strand,
# as wide as at the anus, not a drop on a thread.
MOST_FILL = 1.05
# G4-10 (the user): below 0 (the felt urgency's lowest, -40%) the slime
# goes back from the flexure, at LOWEST_FILL up the ascending colon
# (ASCENDING of the way from the caecum to the flexure)
LOWEST_FILL, ASCENDING = -0.4, 0.3
DROP_PX = 14.0
LIP_PX = 1.9  # the ring of muscle at the anus, each side
SLIME_FILL = 0.7  # of the gut's half-width round it
SLIME_EDGE_PX = 1.4
BUBBLE_EVERY = 26  # points along the gut between the slime's bubbles
# Running: it buzzes as a phone does, BUZZ_PX each way, across and down
# at BUZZ_HZ; at full in RISE_S, still again in SETTLE_S.
BUZZ_PX, BUZZ_HZ = 1.2, (23.0, 31.0)
RISE_S, SETTLE_S = 0.05, 0.1
# G4-7: an omen: it trembles TREMBLE_PX each way at most (half the buzz),
# slower (TREMBLE_HZ), in bursts TREMBLE_ON_S long, TREMBLE_OFF_S apart.
TREMBLE_PX, TREMBLE_HZ = 0.6, (8.0, 11.0)
TREMBLE_ON_S, TREMBLE_OFF_S = 0.3, 0.3
PIVOT = (SIZE[0] / 2, SIZE[1] / 2)  # (it tilts about the box's middle)

GUT = (240, 150, 162)  # (the user's first picture, deeper)
RIM = (198, 92, 108)
SHINE = (255, 208, 214)
SLIME_BLUE = (88, 208, 236)
SLIME_EDGE = (40, 150, 196)
SLIME_SHINE = (200, 246, 255)
BUBBLE = (170, 236, 250, 220)


def _curve(points, step: float = 0.5) -> list[tuple[float, float]]:
    """A Catmull-Rom curve through ``points`` (each its ends doubled)."""
    ends = [points[0], *points, points[-1]]
    out = []
    for i in range(1, len(ends) - 2):
        a, b, c, d = ends[i - 1 : i + 3]
        count = max(2, ceil(hypot(c[0] - b[0], c[1] - b[1]) / step))
        for k in range(count):
            t = k / count
            out.append(tuple(
                0.5 * (2 * b[j] + (c[j] - a[j]) * t + (2 * a[j] - 5 * b[j] + 4 * c[j] - d[j]) * t * t
                       + (3 * b[j] - a[j] - 3 * c[j] + d[j]) * t ** 3)
                for j in (0, 1)
            ))
    out.append(tuple(map(float, points[-1])))
    return out


def _spaced(points, step: float) -> list[tuple[float, float]]:
    """``points`` again, ``step`` px apart along them."""
    run = [0.0]
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        run.append(run[-1] + hypot(bx - ax, by - ay))
    count = max(1, round(run[-1] / step))
    out = []
    for k in range(count + 1):
        at = run[-1] * k / count
        i = min(max(1, bisect_left(run, at)), len(run) - 1)
        part = (at - run[i - 1]) / ((run[i] - run[i - 1]) or 1.0)
        (ax, ay), (bx, by) = points[i - 1], points[i]
        out.append((ax + (bx - ax) * part, ay + (by - ay) * part))
    return out


def _normals(line) -> list[tuple[float, float]]:
    out = []
    for i in range(len(line)):
        (ax, ay), (bx, by) = line[max(0, i - 1)], line[min(len(line) - 1, i + 1)]
        length = hypot(bx - ax, by - ay) or 1.0
        out.append((-(by - ay) / length, (bx - ax) / length))
    return out


def _width(along: float) -> float:
    for (a, wa), (b, wb) in zip(WIDTHS, WIDTHS[1:]):
        if along <= b:
            return wa + (wb - wa) * (along - a) / ((b - a) or 1.0)
    return WIDTHS[-1][1]


@dataclass(frozen=True)
class GutShape:
    """The gut as it is drawn, still: worked out once (``shape``)."""

    line: tuple[tuple[float, float], ...]  # the gut's middle, and on out of the anus (DROP_PX)
    normals: tuple[tuple[float, float], ...]  # (each of line's, to its left)
    gut: int  # how many of line's points are in the gut (the rest: out of the anus)
    plain: tuple[float, ...]  # the gut's half-width, no pouches (the anal canal shut)
    rest: tuple[float, ...]  # with its pouches, still
    lift: tuple[float, ...]  # how much of a pouch's swelling each point gets (0-1)
    pouch: tuple[int, ...]  # which pouch each point is in (-1: none, the rectum on)
    spans: tuple[tuple[int, int], ...]  # each pouch's points (start, stop)
    canal: int  # the first point of the anal canal
    # G4-3: how far each point's band may go to its left and its right:
    # inside a turn no further than the turn's middle (else it folds over)
    room: tuple[tuple[float, float], ...]


@lru_cache(maxsize=1)
def shape() -> GutShape:
    line = _spaced(_curve(PATH), STEP_PX)
    length = STEP_PX * (len(line) - 1) - CANAL_PX
    plain, rest, lift, pouch = [], [], [], []
    canal = len(line)
    for i in range(len(line)):
        along = min(1.0, i * STEP_PX / length)
        width = _width(along)
        if i * STEP_PX > length:  # into the anal canal
            canal = min(canal, i)
            narrow = min(1.0, (i * STEP_PX - length) / NECK_PX)
            width += (CANAL_HALF - width) * narrow * narrow * (3 - 2 * narrow)
        plain.append(width)
        if along >= SMOOTH_FROM:
            rest.append(width)
            lift.append(0.0)
            pouch.append(-1)
            continue
        # round pouches with a pinch between them, fading into the rectum
        part = ((i * STEP_PX) % POUCH_PX) / POUCH_PX
        fade = min(1.0, (SMOOTH_FROM - along) * length / POUCH_PX)
        rest.append(width * (1 + POUCH * (sin(pi * part) ** 0.7 - 0.5) * 2 * fade))
        lift.append(sin(pi * part) ** 0.5 * fade)  # (round, as a balloon)
        pouch.append(int(i * STEP_PX // POUCH_PX))
    spans = []
    for k in range(max(pouch) + 1):
        points = [i for i, p in enumerate(pouch) if p == k]
        spans.append((points[0], points[-1] + 1))
    (ax, ay), (bx, by) = line[-2], line[-1]
    way = ((bx - ax) / STEP_PX, (by - ay) / STEP_PX)
    out = [(bx + way[0] * STEP_PX * k, by + way[1] * STEP_PX * k) for k in range(1, round(DROP_PX / STEP_PX) + 1)]
    everywhere = line + out
    normals = _normals(everywhere)
    return GutShape(
        tuple(everywhere), tuple(normals), len(line), tuple(plain), tuple(rest),
        tuple(lift), tuple(pouch), tuple(spans), canal, _room(everywhere, normals),
    )


def _room(line, normals) -> tuple[tuple[float, float], ...]:
    """G4-3: (left, right) each point's band may reach: inside a turn
    ROOM of how far off the turn's middle is."""
    out = []
    for i in range(len(line)):
        a, b = max(0, i - TURN_SPAN), min(len(line) - 1, i + TURN_SPAN)
        (ax, ay), (bx, by) = normals[a], normals[b]
        turned = abs(atan2(ax * by - ay * bx, ax * bx + ay * by))
        if turned < 1e-6:
            out.append((inf, inf))
            continue
        radius = ROOM * (b - a) * STEP_PX / turned
        # (the way on turning towards the left: the left is the inside;
        # the way on is a normal turned back: (y, -x))
        inside_left = (by - ay) * normals[i][0] - (bx - ax) * normals[i][1] > 0
        out.append((radius, inf) if inside_left else (inf, radius))
    return tuple(out)


def flexure() -> int:
    """G4-2: which of the gut's points is at FLEXURE."""
    line = shape().line[: shape().gut]
    return min(range(len(line)), key=lambda i: hypot(line[i][0] - FLEXURE[0], line[i][1] - FLEXURE[1]))


def slime_reach(fill: float) -> int:
    """How many of the gut's points the slime is over at ``fill``: at 0 up
    to the flexure, at OPEN_AT to the anal canal, at 1 through it (G4-6)."""
    gut = shape()
    start, canal, last = flexure(), gut.canal, gut.gut - 1
    if fill < 0:
        low = round(ASCENDING * start)
        part = max(0.0, 1 - fill / LOWEST_FILL)
        return low + round(part * (start - low)) + 1
    fill = min(1.0, fill)
    if fill <= OPEN_AT:
        return start + round(fill / OPEN_AT * (canal - 1 - start)) + 1
    return canal + round((fill - OPEN_AT) / (1 - OPEN_AT) * (last - canal)) + 1


def drop_out(fill: float) -> float:
    """G4-6: how far out of the anus the slime is (px; 0: not out)."""
    return DROP_PX * max(0.0, min(1.0, (fill - 1) / (MOST_FILL - 1)))


def walls(gut: GutShape, swells=(), opening: float = 0.0) -> list[float]:
    """G4-3: the gut's half-width at each point, its pouches ``swells``
    (0-1 each, Peristalsis) and the anus ``opening`` (0-1, Sphincter)."""
    out = list(gut.rest)
    for k, swell in enumerate(swells):
        if swell > 0:
            for i in range(*gut.spans[k]):
                out[i] *= 1 + SWELL * swell * gut.lift[i]
    if opening > 0:
        for i in range(gut.canal, gut.gut):
            out[i] = gut.plain[i] + opening * max(0.0, OPEN_HALF - gut.plain[i])
    return out


@dataclass(frozen=True)
class Pose:
    """G4-3: the gut and the slime as they are this moment."""

    walls: list[float]  # the gut's half-width at each of its points
    slime: list[float]  # the slime's at each of the line's points, out of the anus too (0: not as far)
    head: int  # the last gut point the slime is over
    ahead_px: float  # how far its round head goes on past that (along the gut)
    out_px: float  # G4-6: how far out of the anus the slime is (0: not out)
    tail: int = 0  # G4-11: the first point the slime is over (passing: on towards the anus)

    def head_blob(self, gut: GutShape) -> tuple[float, float, float, float, float, float]:
        """The slime's head: (x, y, along x, along y, half across, half
        along). Out of the anus (G4-6.1) the round end of the strand, out_px
        on, as round as it is out."""
        (x, y), (nx, ny) = gut.line[self.head], gut.normals[self.head]
        ux, uy = ny, -nx  # (on along the gut)
        width = self.slime[self.head]
        if not self.out_px:
            return x, y, ux, uy, width, self.ahead_px
        return x + ux * self.out_px, y + uy * self.out_px, ux, uy, width, min(width, self.out_px)


def pose(gut: GutShape, fill: float, swells=(), opening: float = 0.0, passing: float | None = None) -> Pose:
    """``passing`` (G4-11, the user: sitting, pushed this share of it):
    all of it on out of the anus, its tail sliding down to it."""
    if passing is not None:
        fill = MOST_FILL
    inside = slime_reach(fill)
    wall = walls(gut, swells, opening)
    slime = [SLIME_FILL * w for w in wall[:inside]] + [0.0] * (len(gut.line) - inside)
    head = inside - 1
    out_px = drop_out(fill)
    # (G4-6.1: out of the anus as wide as there, as far as it is out)
    for k in range(gut.gut, len(gut.line)):
        if out_px and (k - (gut.gut - 1)) * STEP_PX <= out_px:
            slime[k] = slime[gut.gut - 1]
    # (its head round, but not out of the anus: what is out has dropped)
    ahead = min(slime[head], (gut.gut - 1 - head) * STEP_PX)
    tail = 0
    if passing is not None:
        tail = min(len(slime), round(max(0.0, min(1.0, passing)) * gut.gut))
        for i in range(tail):
            slime[i] = 0.0
        if tail >= gut.gut:  # (all out: gone)
            slime = [0.0] * len(slime)
    return Pose(wall, slime, head, ahead, out_px, min(tail, gut.gut - 1))


class Peristalsis:
    """G4-3: waves squeezing the slime on: each pouch swells and shrinks in
    ``pouch_s``, the next one starting ``lag_s`` after it. A new wave can
    start before the last is through (the user: a bad cramp)."""

    def __init__(self, pouches: int, every_s: float | None = WAVE_EVERY_S) -> None:
        self.pouches = pouches
        self.every_s = every_s  # (None: only when told, ``wave``)
        self.pouch_s, self.lag_s = POUCH_S, LAG_S  # (a wave's, unless it is told)
        self.waves: list[list[float]] = []  # each going: [since it started, strength, pouch_s, lag_s]
        self._next_s = every_s

    def wave(self, strength: float = 1.0, pouch_s: float | None = None, lag_s: float | None = None) -> None:
        self.waves.append([0.0, strength, pouch_s or self.pouch_s, lag_s or self.lag_s])

    @property
    def active(self) -> bool:
        return bool(self.waves)

    def length_s(self, pouch_s: float | None = None, lag_s: float | None = None) -> float:
        """How long a wave takes, the caecum to the rectum."""
        return (self.pouches - 1) * (lag_s or self.lag_s) + (pouch_s or self.pouch_s)

    def tick(self, dt: float) -> None:
        for wave in self.waves:
            wave[0] += dt
        self.waves = [w for w in self.waves if w[0] < self.length_s(w[2], w[3])]
        if self.every_s is not None:
            self._next_s -= dt
            if self._next_s <= 0:
                self._next_s += self.every_s
                self.wave()

    def swells(self) -> tuple[float, ...]:
        """How much each pouch is swollen (0-1; of two waves, the more)."""
        if not self.waves:
            return ()
        out = [0.0] * self.pouches
        for since, strength, pouch_s, lag_s in self.waves:
            for k in range(self.pouches):
                part = (since - k * lag_s) / pouch_s
                if 0 < part < 1:
                    out[k] = max(out[k], strength * sin(pi * part))
        return tuple(out)


class Sphincter:
    """G4-3: the anus, opening (0-1); G4-6 (the user): from OPEN_AT on,
    OPEN_S for all the way, shutting again below it."""

    def __init__(self) -> None:
        self.opening = 0.0

    @staticmethod
    def wanted(fill: float) -> float:
        return 1.0 if fill >= OPEN_AT else 0.0

    def tick(self, dt: float, fill: float) -> float:
        wanted, most = self.wanted(fill), max(0.0, dt) / OPEN_S
        self.opening += max(-most, min(most, wanted - self.opening))
        return self.opening


class Shake:
    """G4-3: running, the gut buzzes as a phone does (the user: not
    swinging): (across, down px, tilt degrees) each moment; on its own,
    whatever else the gut does."""

    def __init__(self) -> None:
        self.amount = 0.0  # (0-1)
        self.time_s = 0.0

    def tick(self, dt: float, running: bool) -> tuple[float, float, float]:
        dt = max(0.0, dt)
        if running:
            self.amount = min(1.0, self.amount + dt / RISE_S)
        else:
            self.amount = max(0.0, self.amount - dt / SETTLE_S)
        if self.amount < 1e-9:  # (still; not a sliver left over)
            self.amount = 0.0
            self.time_s = 0.0
            return 0.0, 0.0, 0.0
        self.time_s += dt
        # (two quick shudders, across and down, never quite in step)
        buzz = self.amount * BUZZ_PX
        return buzz * sin(2 * pi * BUZZ_HZ[0] * self.time_s), buzz * sin(2 * pi * BUZZ_HZ[1] * self.time_s + 1.3), 0.0


class Tremble:
    """G4-7 (the user): the gut trembling a little before a cramp (the
    omen), in bursts, each rising and dying away: (across, down px, tilt
    degrees), added to the buzz."""

    def __init__(self) -> None:
        self.time_s = 0.0

    def tick(self, dt: float, omen: bool) -> tuple[float, float, float]:
        if not omen:
            self.time_s = 0.0
            return 0.0, 0.0, 0.0
        self.time_s += max(0.0, dt)
        within = self.time_s % (TREMBLE_ON_S + TREMBLE_OFF_S)
        if within >= TREMBLE_ON_S:
            return 0.0, 0.0, 0.0
        size = TREMBLE_PX * sin(pi * within / TREMBLE_ON_S)
        time_s = self.time_s
        return size * sin(2 * pi * TREMBLE_HZ[0] * time_s), size * sin(2 * pi * TREMBLE_HZ[1] * time_s + 0.7), 0.0


class _Band:
    """A strip along some of the gut's points (``parts``: (start, stop)
    each), as wide as it is told each time; only what changed is moved."""

    def __init__(self, into, gut: GutShape, parts, color, scale: float = 1.0, grow: float = 0.0, side: float = 0.0):
        from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat

        self.points = [i for start, stop in parts for i in range(start, stop)]
        self.frame = [(*gut.line[i], *gut.normals[i]) for i in self.points]
        self.room = [gut.room[i] if side == 0 else (inf, inf) for i in self.points]
        self.scale, self.grow, self.side = scale, grow, side
        self.data = GeomVertexData("band", GeomVertexFormat.getV3(), Geom.UHDynamic)
        self.data.setNumRows(2 * len(self.points))
        drawn = GeomTriangles(Geom.UHStatic)
        first = 0
        for start, stop in parts:
            for j in range(stop - start - 1):
                a = 2 * (first + j)
                drawn.addVertices(a, a + 1, a + 3)
                drawn.addVertices(a, a + 3, a + 2)
            first += stop - start
        geom = Geom(self.data)
        geom.addPrimitive(drawn)
        node = GeomNode("band")
        node.addGeom(geom)
        self.node = into.attachNewNode(node)
        self.node.setColor(*(c / 255 for c in (*color, 255)[:4]))
        self._last: list[float | None] = [None] * len(self.points)

    def set(self, widths) -> None:
        scale, grow = self.scale, self.grow
        new = [max(0.0, scale * widths[i] + grow) if widths[i] > 0 else 0.0 for i in self.points]
        last = self._last
        changed = [j for j in range(len(new)) if new[j] != last[j]]
        if not changed:
            return
        low, high = changed[0], changed[-1] + 1
        floats = array("f")
        side = self.side
        for (x, y, nx, ny), (left, right), w in zip(self.frame[low:high], self.room[low:high], new[low:high]):
            mx, my = x + nx * w * side, y + ny * w * side
            left, right = min(w, left), min(w, right)
            floats.extend((mx + nx * left, 0.0, -(my + ny * left), mx - nx * right, 0.0, -(my - ny * right)))
        corners = memoryview(self.data.modifyArray(0)).cast("B").cast("f")
        corners[6 * low : 6 * high] = floats
        self._last = new


class _Blobs:
    """Ellipses, each (x, y, along x, along y, half across, half along) as
    it is told each time (0 wide: not there)."""

    SIDES = 24

    def __init__(self, into, count: int, color):
        from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat

        self.count = count
        self.data = GeomVertexData("blobs", GeomVertexFormat.getV3(), Geom.UHDynamic)
        self.data.setNumRows(count * (self.SIDES + 1))
        drawn = GeomTriangles(Geom.UHStatic)
        for k in range(count):
            middle = k * (self.SIDES + 1)
            for i in range(self.SIDES):
                drawn.addVertices(middle, middle + 1 + i, middle + 1 + (i + 1) % self.SIDES)
        geom = Geom(self.data)
        geom.addPrimitive(drawn)
        node = GeomNode("blobs")
        node.addGeom(geom)
        self.node = into.attachNewNode(node)
        self.node.setColor(*(c / 255 for c in (*color, 255)[:4]))
        self._turns = [(cos(2 * pi * i / self.SIDES), sin(2 * pi * i / self.SIDES)) for i in range(self.SIDES)]
        self._last = None

    def set(self, blobs) -> None:
        blobs = tuple(blobs)
        if blobs == self._last:
            return
        self._last = blobs
        floats = array("f")
        for x, y, ux, uy, across, along in blobs:
            floats.extend((x, 0.0, -y))
            for c, s in self._turns:
                # (across: to the left of the way along)
                px, py = x + ux * along * c - uy * across * s, y + uy * along * c + ux * across * s
                floats.extend((px, 0.0, -py))
        corners = memoryview(self.data.modifyArray(0)).cast("B").cast("f")
        corners[:] = floats


class ColonView:
    """G4-3: the gut and its slime over the view: made once, then each
    moment (``tick``) as the wave, the anus and the running have them.
    ``box`` is laid at ``at`` (screen px, its top left) ``scale`` times as
    large, shaking about it."""

    def __init__(self, layer, at: tuple[float, float], scale: float, every_s: float | None = None) -> None:
        self.at, self.scale = at, scale
        self.gut = shape()
        self.peristalsis = Peristalsis(len(self.gut.spans), every_s)
        self.sphincter = Sphincter()
        self.shake = Shake()
        self.tremble = Tremble()  # G4-7
        self.fill = 0.0
        self.passing: float | None = None  # G4-11
        self.waved = 0  # G4-6: the last of the game's waves started (squeeze)
        self.offset = (0.0, 0.0, 0.0)  # (Shake's and Tremble's)
        self.box = layer.root.attachNewNode("gut")
        self.box.setScale(scale)
        self.inner = self.box.attachNewNode("colon")
        self.inner.setPos(-PIVOT[0], 0, PIVOT[1])
        self._place()
        self._build(layer)
        self.now: Pose | None = None
        self.draw()

    def _build(self, layer) -> None:
        gut, inner = self.gut, self.inner
        whole = [(0, gut.gut)]
        tail = _spaced(_curve(APPENDIX), STEP_PX)
        tail_widths = [APPENDIX_PX * (1 - 0.25 * i / max(1, len(tail) - 1)) for i in range(len(tail))]
        self.walls, self.caps = [], []
        for grow, color in ((RIM_PX, RIM), (0.0, GUT)):  # (the appendix: still)
            points, triangles = band(tail, [w + grow for w in tail_widths])
            layer.mesh(points, [color] * len(points), triangles, inner)
            layer.ellipse(*tail[-1], tail_widths[-1] + grow, tail_widths[-1] + grow, color, into=inner)
            self.walls.append(_Band(inner, gut, whole, color, grow=grow))
            self.caps.append((_Blobs(inner, 1, color), grow))  # (the caecum's end; the anus is open)
        # a short gleam on each pouch, nearer the outside of the turn
        each = max(2, round(POUCH_PX / STEP_PX))
        last = round(SMOOTH_FROM * (gut.gut - 1))
        parts = [(start, start + each // 2 + 1) for start in range(each // 4, last - each // 2, each)]
        self.gleam = _Band(inner, gut, parts, SHINE, scale=0.11, side=4.6)
        # (SLIME_FILL of the gut to its edge's outside; G4-6.1: and on out
        # of the anus)
        on_out = [(0, len(gut.line))]
        self.slime_edge = _Band(inner, gut, on_out, SLIME_EDGE)
        self.slime_edge_ends = _Blobs(inner, 2, SLIME_EDGE)
        self.slime = _Band(inner, gut, on_out, SLIME_BLUE, grow=-SLIME_EDGE_PX)
        self.slime_ends = _Blobs(inner, 2, SLIME_BLUE)
        self.slime_shine = _Band(inner, gut, on_out, SLIME_SHINE, scale=0.2, side=2.2)
        self.bubble_at = list(range(BUBBLE_EVERY // 2, gut.gut, BUBBLE_EVERY))
        self.bubbles = _Blobs(inner, len(self.bubble_at) + 1, BUBBLE)  # (and the gleam on its head)
        self.lips = _Blobs(inner, 2, RIM)

    def _place(self) -> None:
        dx, dy, tilt = self.offset
        x, y = self.at[0] + PIVOT[0] * self.scale + dx, self.at[1] + PIVOT[1] * self.scale + dy
        self.box.setPos(x, 0, -y)
        self.box.setR(tilt)

    def show(self, fill: float, passing: float | None = None) -> None:
        if fill != self.fill or passing != self.passing:
            self.fill, self.passing = fill, passing
            self.draw()

    def squeeze(self, waves) -> None:
        """G4-6: start each of ``waves`` (felt_urgency.Wave) not started yet."""
        for wave in waves:
            if wave.number > self.waved:
                self.waved = wave.number
                self.peristalsis.wave(wave.strength)

    def tick(self, dt: float, running: bool, omen: bool = False) -> None:
        self.peristalsis.tick(dt)
        buzz, tremble = self.shake.tick(dt, running), self.tremble.tick(dt, omen)
        self.offset = tuple(a + b for a, b in zip(buzz, tremble))
        self._place()
        self.draw(dt)

    def to_screen(self, point: tuple[float, float]) -> tuple[float, float]:
        """Where a point of the gut's box (px) is on the screen, now."""
        from panda3d.core import Point3

        found = self.box.getParent().getRelativePoint(self.inner, Point3(point[0], 0, -point[1]))
        return found.x, -found.z

    def draw(self, dt: float = 0.0) -> None:
        gut = self.gut
        opening = self.sphincter.tick(dt, self.fill if self.passing is None else MOST_FILL)  # (G4-11: passing, open)
        now = self.now = pose(gut, self.fill, self.peristalsis.swells(), opening, self.passing)
        line, normals, wall, slime = gut.line, gut.normals, now.walls, now.slime
        for band in (*self.walls, self.gleam):
            band.set(wall)
        x, y = line[0]
        tx, ty = line[now.tail]  # G4-11: the slime's tail (passing: on down)
        for blobs, grow in self.caps:
            blobs.set([(x, y, 1.0, 0.0, wall[0] + grow, wall[0] + grow)])
        for band in (self.slime_edge, self.slime, self.slime_shine):
            band.set(slime)
        # its two ends: round at the caecum, its head round (out of the
        # anus: as far out as it is)
        hx, hy, ux, uy, across, along = now.head_blob(gut)
        for blobs, grow in ((self.slime_edge_ends, 0.0), (self.slime_ends, -SLIME_EDGE_PX)):
            ahead = max(0.0, along + grow)
            blobs.set([
                (tx, ty, 1.0, 0.0, max(0.0, slime[now.tail] + grow), max(0.0, slime[now.tail] + grow)),
                (hx, hy, ux, uy, max(0.0, across + grow), ahead),
            ])
        bubbles = []
        for k, i in enumerate(self.bubble_at):
            if i < now.head - BUBBLE_EVERY // 3:
                (px, py), (nx, ny), width = line[i], normals[i], slime[i]
                side = -0.35 if k % 2 else 0.1
                bubbles.append((px + nx * width * side, py + ny * width * side, 1.0, 0.0, 0.2 * width, 0.2 * width))
            else:
                bubbles.append((0.0, 0.0, 1.0, 0.0, 0.0, 0.0))
        (nx, ny), width = normals[now.head], slime[now.head]
        bubbles.append((hx + nx * 0.45 * width, hy + ny * 0.45 * width, 1.0, 0.0, 0.24 * width, 0.24 * width))
        self.bubbles.set(bubbles)
        # the ring of muscle round the anus, as wide open as it is
        (ax, ay), (nx, ny), width = line[gut.gut - 1], normals[gut.gut - 1], wall[gut.gut - 1] + RIM_PX / 2
        self.lips.set([(ax + nx * width * s, ay + ny * width * s, 1.0, 0.0, LIP_PX, LIP_PX) for s in (1, -1)])


def band(line, widths, side: float = 0.0) -> tuple[list, list]:
    """The points and triangles of a band along ``line``, ``widths`` each
    side of it; ``side``: moved off the middle (of the width, + left)."""
    points, triangles = [], []
    for (x, y), (nx, ny), width in zip(line, _normals(line), widths):
        middle = (x + nx * width * side, y + ny * width * side)
        points += [(middle[0] + nx * width, middle[1] + ny * width), (middle[0] - nx * width, middle[1] - ny * width)]
    for i in range(len(line) - 1):
        a = 2 * i
        triangles += [(a, a + 1, a + 3), (a, a + 3, a + 2)]
    return points, triangles
