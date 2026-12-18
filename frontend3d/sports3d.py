"""M1c-6d: the track, the football pitch inside it and the courts
(campus_plan.TRACK, COURTS), seen only, as the rest of the campus
(campus3d: not lit; the ground in layers).

The track: its lanes round the oval and along the 100 m straight run on
past both ends of the oval's south straight; the lanes' lines; a start and
a finish line across the straight. Inside it the pitch's lines and two
goals. Each court its surface (the lines' area another color), its lines,
and what stands on it: a tennis court's net and its fence's posts and
rails, a basketball court's two hoops, a volleyball court's net.
"""

from __future__ import annotations

from math import cos, pi, sin

from panda3d.core import NodePath

import campus_plan as cp
from frontend3d import colors3d
from frontend3d.campus3d import FOOT, LAWN, MARKS, campus_box, finish, world

LINES = MARKS + 1  # over a court's inner color
from frontend3d.geometry import Mesh, Rgb

LINE = 0.08  # m: a painted line's width
CURVE_STEPS = 28  # each half circle of the oval
SPRINT_START = 5.0  # m from the straight's west end: its start line
GOAL = (5.0, 2.0, 0.12)  # wide, high, the posts' thickness
NET_POST = 0.1
TENNIS_NET = 1.07
VOLLEYBALL_NET = (1.43, 2.43)  # the net's foot and top
FENCE_HIGH, FENCE_EVERY = 3.0, 3.0
HOOP = (3.05, 1.8, 1.05, 1.2)  # the rim's height, the board's width and height, the pole behind the end line


class Sports:
    def __init__(self) -> None:
        self.ground = Mesh("campus_sports_ground")  # surfaces (the lawns' layer)
        self.inner = Mesh("campus_sports_inner")  # a court's lines' area, over its surface
        self.marks = Mesh("campus_sports_marks")  # the lines (over both)
        self.solid = Mesh("campus_sports_solid")  # nets, goals, hoops, fences


def sports_parts() -> Sports:
    parts = Sports()
    _track(parts)
    _pitch(parts)
    for court in cp.COURTS:
        _court(parts, court)
    return parts


def build_sports() -> NodePath:
    parts = sports_parts()
    root = NodePath("campus_sports")
    for mesh, layer in ((parts.ground, LAWN), (parts.inner, MARKS), (parts.marks, LINES)):
        finish(mesh, shade=False)
        root.attachNewNode(mesh.node()).setDepthOffset(layer)
    finish(parts.solid)
    root.attachNewNode(parts.solid.node())
    return root


# --- on the ground ------------------------------------------------------------


def lay(mesh: Mesh, points, color: Rgb) -> None:
    """A flat convex shape on the ground, ``points`` (campus x, y) round it
    either way."""
    if _turn(points) < 0:
        points = points[::-1]
    mesh.flat([world(x, y, FOOT) for x, y in points], color, (0, 0, 1))


def _turn(points) -> float:
    area = 0.0
    for (ax, ay), (bx, by) in zip(points, points[1:] + points[:1]):
        area += ax * by - bx * ay
    return area


def strip(mesh: Mesh, path, width: float, color: Rgb, closed: bool = False) -> None:
    """A band ``width`` wide along ``path`` (campus points)."""
    points = list(path) + ([path[0]] if closed else [])
    for (ax, ay), (bx, by) in zip(points, points[1:]):
        dx, dy = bx - ax, by - ay
        length = (dx * dx + dy * dy) ** 0.5 or 1.0
        nx, ny = -dy / length * width / 2, dx / length * width / 2
        lay(mesh, [(ax + nx, ay + ny), (ax - nx, ay - ny), (bx - nx, by - ny), (bx + nx, by + ny)], color)


def outline(mesh: Mesh, rect: cp.Rect, color: Rgb = colors3d.CAMPUS_LINE) -> None:
    x0, y0, x1, y1 = rect
    strip(mesh, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], LINE, color, closed=True)


def ring(middle, radius: float, steps: int = 24, start: float = 0.0, turn: float = 2 * pi):
    x, y = middle
    return [(x + radius * cos(start + turn * k / steps), y + radius * sin(start + turn * k / steps)) for k in range(steps + 1)]


# --- the track ----------------------------------------------------------------


def stadium(track: cp.Track, radius: float) -> list[cp.Spot]:
    """The oval at ``radius`` from the curves' middles, counter-clockwise
    from the south straight's west end."""
    mx, my = track.middle
    half = track.straight / 2
    east, west = (mx + half, my), (mx - half, my)
    points = [(mx - half, my - radius), (mx + half, my - radius)]
    points += ring(east, radius, CURVE_STEPS, -pi / 2, pi)[1:]
    points += [(mx - half, my + radius)]
    points += ring(west, radius, CURVE_STEPS, pi / 2, pi)[1:-1]
    return points


def _track(parts: Sports) -> None:
    track = cp.TRACK
    inner, outer = stadium(track, track.inner_radius), stadium(track, track.outer_radius)
    for a, b, c, d in zip(inner, inner[1:] + inner[:1], outer[1:] + outer[:1], outer):
        lay(parts.ground, [a, b, c, d], colors3d.TRACK)
    # The infield: the grass inside the inner kerb.
    mx, my = track.middle
    for a, b in zip(inner, inner[1:] + inner[:1]):
        lay(parts.ground, [(mx, my), a, b], colors3d.CAMPUS_FIELD)
    # The 100 m straight past the oval's ends.
    sx0, sy0, sx1, sy1 = track.sprint_rect
    half = track.straight / 2
    for a, b in ((sx0, mx - half), (mx + half, sx1)):
        lay(parts.ground, [(a, sy0), (b, sy0), (b, sy1), (a, sy1)], colors3d.TRACK)
    # The lanes' lines round the oval and along the straight.
    for lane in range(track.lanes + 1):
        radius = track.inner_radius + lane * track.lane_width
        strip(parts.marks, stadium(track, radius), LINE, colors3d.CAMPUS_LINE, closed=True)
        y = my - radius
        if y <= sy1 + 1e-6:
            for a, b in ((sx0, mx - half), (mx + half, sx1)):
                strip(parts.marks, [(a, y), (b, y)], LINE, colors3d.CAMPUS_LINE)
    for x in (sx0 + SPRINT_START, sx0 + SPRINT_START + 100.0):
        strip(parts.marks, [(x, sy0), (x, sy1)], LINE * 2, colors3d.CAMPUS_LINE)


def _pitch(parts: Sports) -> None:
    x0, y0, x1, y1 = cp.TRACK.field
    mx, my = (x0 + x1) / 2, (y0 + y1) / 2
    outline(parts.marks, (x0, y0, x1, y1))
    strip(parts.marks, [(mx, y0), (mx, y1)], LINE, colors3d.CAMPUS_LINE)
    strip(parts.marks, ring((mx, my), 6.0), LINE, colors3d.CAMPUS_LINE)
    deep, wide = 10.0, 24.0
    for end, way in ((x0, 1), (x1, -1)):
        a, b = sorted((end, end + way * deep))
        outline(parts.marks, (a, my - wide / 2, b, my + wide / 2))
        _goal(parts.solid, end, my, way)


def _goal(mesh: Mesh, x: float, y: float, way: int) -> None:
    """On the goal line at ``x``, open towards ``way`` (1: east)."""
    wide, high, post = GOAL
    color = colors3d.CAMPUS_LINE
    for side in (-1, 1):
        py = y + side * wide / 2
        campus_box(mesh, (x - post / 2, py - post / 2, 0), (x + post / 2, py + post / 2, high), color)
        back = x - way * 1.5
        a, b = sorted((x, back))
        campus_box(mesh, (a, py - post / 4, 0), (b, py + post / 4, post / 2), color)
    campus_box(mesh, (x - post / 2, y - wide / 2 - post / 2, high - post), (x + post / 2, y + wide / 2 + post / 2, high), color)


# --- the courts ---------------------------------------------------------------


def play_rect(court: cp.Court) -> cp.Rect:
    x0, y0, x1, y1 = court.rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = court.play
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def _court(parts: Sports, court: cp.Court) -> None:
    x0, y0, x1, y1 = court.rect
    out_color, in_color = colors3d.COURT_COLORS[court.kind]
    lay(parts.ground, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], out_color)
    play = play_rect(court)
    {"tennis": _tennis, "basketball": _basketball, "volleyball": _volleyball}[court.kind](parts, court, play, in_color)
    outline(parts.marks, play)


def _middle_line(parts: Sports, play: cp.Rect) -> None:
    px0, py0, px1, py1 = play
    strip(parts.marks, [(px0, (py0 + py1) / 2), (px1, (py0 + py1) / 2)], LINE, colors3d.CAMPUS_LINE)


def _surface(parts: Sports, rect: cp.Rect, color: Rgb) -> None:
    x0, y0, x1, y1 = rect
    lay(parts.inner, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], color)


def _net(mesh: Mesh, x0: float, x1: float, y: float, low: float, high: float, color: Rgb) -> None:
    """A net across the court at ``y``: seen from both sides."""
    front = [world(x0, y, FOOT + low), world(x1, y, FOOT + low), world(x1, y, FOOT + high), world(x0, y, FOOT + high)]
    mesh.flat(front, color, (0, -1, 0))
    mesh.flat(front[::-1], color, (0, 1, 0))


def _tennis(parts: Sports, court: cp.Court, play: cp.Rect, inside: Rgb) -> None:
    px0, py0, px1, py1 = play
    _surface(parts, play, inside)
    cx, cy = (px0 + px1) / 2, (py0 + py1) / 2
    single = (px1 - px0 - 8.23) / 2  # the singles' sidelines
    for x in (px0 + single, px1 - single):
        strip(parts.marks, [(x, py0), (x, py1)], LINE, colors3d.CAMPUS_LINE)
    for y in (cy - 6.4, cy + 6.4):
        strip(parts.marks, [(px0 + single, y), (px1 - single, y)], LINE, colors3d.CAMPUS_LINE)
    strip(parts.marks, [(cx, cy - 6.4), (cx, cy + 6.4)], LINE, colors3d.CAMPUS_LINE)
    p = NET_POST / 2
    for x in (px0 - 0.9, px1 + 0.9):
        campus_box(parts.solid, (x - p, cy - p, 0), (x + p, cy + p, TENNIS_NET), colors3d.CAMPUS_POST)
    _net(parts.solid, px0 - 0.9, px1 + 0.9, cy, 0.0, TENNIS_NET - 0.1, colors3d.COURT_NET)
    _net(parts.solid, px0 - 0.9, px1 + 0.9, cy, TENNIS_NET - 0.1, TENNIS_NET, colors3d.CAMPUS_LINE)
    # The fence round it: posts and two rails (the wire is not drawn).
    x0, y0, x1, y1 = court.rect
    corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        count = max(1, round(max(abs(bx - ax), abs(by - ay)) / FENCE_EVERY))
        for i in range(count):
            x, y = ax + (bx - ax) * i / count, ay + (by - ay) * i / count
            campus_box(parts.solid, (x - 0.04, y - 0.04, 0), (x + 0.04, y + 0.04, FENCE_HIGH), colors3d.CAMPUS_RAIL)
        for z in (FENCE_HIGH - 0.05, 1.0):
            lo = (min(ax, bx) - 0.03, min(ay, by) - 0.03, z)
            hi = (max(ax, bx) + 0.03, max(ay, by) + 0.03, z + 0.05)
            campus_box(parts.solid, lo, hi, colors3d.CAMPUS_RAIL)


def _basketball(parts: Sports, court: cp.Court, play: cp.Rect, inside: Rgb) -> None:
    px0, py0, px1, py1 = play
    _surface(parts, play, inside)
    cx, cy = (px0 + px1) / 2, (py0 + py1) / 2
    _middle_line(parts, play)
    strip(parts.marks, ring((cx, cy), 1.8), LINE, colors3d.CAMPUS_LINE)
    rim, board_w, board_h, behind = HOOP
    for end, way in ((py0, 1), (py1, -1)):
        hoop_y = end + way * 1.575
        outline(parts.marks, (cx - 2.45, min(end, end + way * 5.8), cx + 2.45, max(end, end + way * 5.8)))
        start = 0 if way > 0 else pi
        strip(parts.marks, ring((cx, hoop_y), 6.75, 20, start, pi), LINE, colors3d.CAMPUS_LINE)
        # The pole behind the end line, the arm over to the board.
        pole = end - way * behind
        a, b = sorted((pole, end + way * 1.2))
        campus_box(parts.solid, (cx - 0.1, pole - 0.1, 0), (cx + 0.1, pole + 0.1, rim + 0.55), colors3d.CAMPUS_POST)
        campus_box(parts.solid, (cx - 0.06, a, rim + 0.4), (cx + 0.06, b, rim + 0.55), colors3d.CAMPUS_POST)
        by = end + way * 1.2
        campus_box(parts.solid, (cx - board_w / 2, by - 0.03, rim - 0.15), (cx + board_w / 2, by + 0.03, rim - 0.15 + board_h),
                   colors3d.CAMPUS_LINE)
        r = 0.23
        for lo, hi in (((cx - r, hoop_y - r), (cx + r, hoop_y - r + 0.03)), ((cx - r, hoop_y + r - 0.03), (cx + r, hoop_y + r)),
                       ((cx - r, hoop_y - r), (cx - r + 0.03, hoop_y + r)), ((cx + r - 0.03, hoop_y - r), (cx + r, hoop_y + r))):
            campus_box(parts.solid, (*lo, rim - 0.02), (*hi, rim), colors3d.COURT_RIM)


def _volleyball(parts: Sports, court: cp.Court, play: cp.Rect, inside: Rgb) -> None:
    px0, py0, px1, py1 = play
    _surface(parts, play, inside)
    cx, cy = (px0 + px1) / 2, (py0 + py1) / 2
    _middle_line(parts, play)
    for y in (cy - 3.0, cy + 3.0):
        strip(parts.marks, [(px0, y), (px1, y)], LINE, colors3d.CAMPUS_LINE)
    low, high = VOLLEYBALL_NET
    p = NET_POST / 2
    for x in (px0 - 1.0, px1 + 1.0):
        campus_box(parts.solid, (x - p, cy - p, 0), (x + p, cy + p, high + 0.1), colors3d.CAMPUS_POST)
    _net(parts.solid, px0 - 1.0, px1 + 1.0, cy, low, high - 0.07, colors3d.COURT_NET)
    _net(parts.solid, px0 - 1.0, px1 + 1.0, cy, high - 0.07, high, colors3d.CAMPUS_LINE)
