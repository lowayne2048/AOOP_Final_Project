"""G4-1: how urgent it is, drawn as a large intestine (the user's pictures:
the shape of a cartoon colon, a little lopsided, in a deeper rose pink)
that water-blue slime fills, from the caecum on along the gut, and at 100%
it is out of the anus (G4-1.1). G4-2 (the user, to keep the player on
edge): it is not the true urgency: at 0% the slime is already up to the
bend from the transverse to the descending colon (``FLEXURE``), and goes
on from there; as the urgency falls (a while's going) it goes back again.
The true urgency is in the developer tools (debug3d).

The gut is a line through the screen (``PATH``, px in a box ``SIZE``
across, the caecum at the bottom left) with a half-width along it
(``WIDTHS``), bulging in pouches (``POUCH_PX`` long) as a colon does; the
slime is a narrower band inside it, as far along as the urgency. It does
not tell a while's urgency from the lasting kind, nor change at 80% (the
user: the player is not to know).
"""

from __future__ import annotations

from bisect import bisect_left
from functools import lru_cache
from math import ceil, hypot, pi, sin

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
CANAL_PX, NECK_PX, CANAL_HALF = 14.0, 5.0, 3.2  # the anal canal: long, narrowing over, half-width
# G4-1.1 (the user): at 100% the slime is past the anus, OVERFLOW_PX
# out, a drop at its end.
OVERFLOW_PX, DROP_PX = 10.0, 3.4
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
SLIME = 0.52  # of the gut's half-width
SLIME_LUMP, SLIME_LUMP_PX = 0.08, 13.0  # how lumpy the slime is, and how long a lump
HEAD_PX = 6.0  # its rounder head
BUBBLE_EVERY = 26  # points along the gut between its bubbles
STEP_PX = 1.5  # between the points along the gut
FILL_STEPS = 240  # the slime moves on in steps this fine (Hud.fill)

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


@lru_cache(maxsize=1)
def gut() -> tuple[tuple[tuple[float, float], ...], tuple[float, ...], tuple[float, ...]]:
    """The gut: points along its middle (px in the box), their half-width
    with the pouches, and the same without."""
    line = _spaced(_curve(PATH), STEP_PX)
    length = STEP_PX * (len(line) - 1) - CANAL_PX
    plain, pouched = [], []
    for i in range(len(line)):
        along = min(1.0, i * STEP_PX / length)
        width = _width(along)
        if i * STEP_PX > length:  # into the anal canal
            narrow = min(1.0, (i * STEP_PX - length) / NECK_PX)
            width += (CANAL_HALF - width) * narrow * narrow * (3 - 2 * narrow)
        plain.append(width)
        if along >= SMOOTH_FROM:
            pouched.append(width)
            continue
        # round pouches with a pinch between them, fading into the rectum
        swell = sin(pi * ((i * STEP_PX) % POUCH_PX) / POUCH_PX) ** 0.7
        fade = min(1.0, (SMOOTH_FROM - along) * length / POUCH_PX)
        pouched.append(width * (1 + POUCH * (swell - 0.5) * 2 * fade))
    return tuple(line), tuple(pouched), tuple(plain)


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


@lru_cache(maxsize=1)
def slime_line() -> tuple[tuple[tuple[float, float], ...], tuple[float, ...]]:
    """Where the slime can go (the gut, and out of the anus OVERFLOW_PX
    on), and the gut's plain half-width there."""
    line, _, plain = gut()
    (ax, ay), (bx, by) = line[-2], line[-1]
    way = ((bx - ax) / STEP_PX, (by - ay) / STEP_PX)
    out = [(bx + way[0] * STEP_PX * k, by + way[1] * STEP_PX * k) for k in range(1, round(OVERFLOW_PX / STEP_PX) + 1)]
    return line + tuple(out), plain + (CANAL_HALF,) * len(out)


def flexure() -> int:
    """G4-2: which of the gut's points is at FLEXURE."""
    line = gut()[0]
    return min(range(len(line)), key=lambda i: hypot(line[i][0] - FLEXURE[0], line[i][1] - FLEXURE[1]))


def slime_reach(fill: float) -> int:
    """How many of slime_line's points the slime is over at ``fill``
    (0-1): at 0 up to the flexure, at 1 out of the anus."""
    start, last = flexure(), len(slime_line()[0]) - 1
    return start + round(max(0.0, min(1.0, fill)) * (last - start)) + 1


def draw(layer, x: float, y: float, into=None) -> object:
    """The gut, empty, its box's top left at (x, y)."""

    node = (into or layer.root).attachNewNode("colon")
    line, pouched, _ = gut()
    at = [(x + px, y + py) for px, py in line]
    tail = [(x + px, y + py) for px, py in _spaced(_curve(APPENDIX), STEP_PX)]
    tail_widths = [APPENDIX_PX * (1 - 0.25 * i / max(1, len(tail) - 1)) for i in range(len(tail))]
    for grow, color in ((RIM_PX, RIM), (0.0, GUT)):
        for points, widths in ((tail, tail_widths), (at, pouched)):
            shape = band(points, [w + grow for w in widths])
            layer.mesh(shape[0], [color] * len(shape[0]), shape[1], node)
            for end, width in ((points[0], widths[0]), (points[-1], widths[-1])):
                layer.ellipse(end[0], end[1], width + grow, width + grow, color, into=node)
    # a short gleam on each pouch, nearer the outside of the turn
    each = max(2, round(POUCH_PX / STEP_PX))
    last = round(SMOOTH_FROM * (len(at) - 1))
    for start in range(each // 4, last - each // 2, each):
        stretch = slice(start, start + each // 2 + 1)
        shape = band(at[stretch], [0.11 * w for w in pouched[stretch]], side=4.6)
        layer.mesh(shape[0], [SHINE] * len(shape[0]), shape[1], node)
    return node


def slime_widths(reach: int) -> list[float]:
    """The slime's half-width at each of its ``reach`` points: a little
    lumpy, its head rounder."""
    plain = slime_line()[1]
    out = []
    for i in range(reach):
        lump = 1 + SLIME_LUMP * sin(2 * pi * i * STEP_PX / SLIME_LUMP_PX)
        head = 1 + 0.18 * max(0.0, 1 - (reach - 1 - i) * STEP_PX / HEAD_PX)
        out.append(SLIME * plain[i] * lump * head)
    return out


def draw_slime(layer, x: float, y: float, fill: float, into=None):
    """The slime at ``fill`` (0-1, slime_reach) in the gut drawn at (x, y)."""
    reach = slime_reach(fill)
    node = (into or layer.root).attachNewNode("slime")
    line = slime_line()[0]
    at = [(x + px, y + py) for px, py in line[:reach]]
    inner = slime_widths(reach)
    out = reach > len(gut()[0])  # (out of the anus: a drop at its end)
    for grow, color in ((1.4, SLIME_EDGE), (0.0, SLIME_BLUE)):
        widths = [w + grow for w in inner]
        shape = band(at, widths)
        layer.mesh(shape[0], [color] * len(shape[0]), shape[1], node)
        head = max(widths[-1], DROP_PX + grow) if out else widths[-1]
        for end, width in ((at[0], widths[0]), (at[-1], head)):
            layer.ellipse(end[0], end[1], width, width, color, into=node)
    shine = band(at, [0.2 * w for w in inner], side=2.2)
    layer.mesh(shine[0], [SLIME_SHINE] * len(shine[0]), shine[1], node)
    normals = _normals(at)
    for i in range(BUBBLE_EVERY // 2, reach - BUBBLE_EVERY // 3, BUBBLE_EVERY):
        (px, py), (nx, ny), width = at[i], normals[i], inner[i]
        side = -0.35 if (i // BUBBLE_EVERY) % 2 else 0.1
        layer.ellipse(px + nx * width * side, py + ny * width * side, 0.2 * width, 0.2 * width, BUBBLE, into=node)
    (px, py), (nx, ny), width = at[-1], normals[-1], inner[-1]
    layer.ellipse(px + nx * 0.45 * width, py + ny * 0.45 * width, 0.24 * width, 0.24 * width, SLIME_SHINE, into=node)
    return node
