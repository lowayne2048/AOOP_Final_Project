"""M1c-6d: the track, the pitch and the courts (sports3d)."""

import os
from math import pi

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import campus_plan as cp  # noqa: E402
from frontend3d import colors3d, sports3d  # noqa: E402
from frontend3d.campus3d import FOOT  # noqa: E402

PARTS = sports3d.sports_parts()


def _campus(at):
    west, _, _, north = cp.home_rect()
    return (at[0] + west, at[1] + north, at[2] - FOOT)


def _triangles(mesh, color=None):
    for tri in mesh.triangles:
        rows = [mesh.rows[i] for i in tri]
        if color is None or rows[0][2] == color:
            yield [_campus(at) for at, _, _ in rows], rows[0][1]


def _area(points) -> float:
    (ax, ay, _), (bx, by, _), (cx, cy, _) = points
    return abs((bx - ax) * (cy - ay) - (by - ay) * (cx - ax)) / 2


def _inside(x, y, rect, margin=1e-6) -> bool:
    return rect[0] - margin <= x <= rect[2] + margin and rect[1] - margin <= y <= rect[3] + margin


def test_every_face_is_wound_to_be_seen_from_where_it_faces() -> None:
    for mesh in (PARTS.ground, PARTS.inner, PARTS.marks, PARTS.solid):
        for a, b, c in mesh.triangles:
            (pa, na, _), (pb, _, _), (pc, _, _) = mesh.rows[a], mesh.rows[b], mesh.rows[c]
            u = [q - p for p, q in zip(pa, pb)]
            v = [q - p for p, q in zip(pa, pc)]
            across = (u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0])
            if sum(x * x for x in across) > 1e-12:
                assert sum(x * n for x, n in zip(across, na)) > 0
    # What lies on the ground faces up.
    for mesh in (PARTS.ground, PARTS.inner, PARTS.marks):
        assert {normal for _, normal, _ in mesh.rows} == {(0, 0, 1)}
    assert sports3d.LAWN < sports3d.MARKS < sports3d.LINES  # each layer over the one before


def test_the_track_is_a_300_m_oval_with_the_straight_run_on_past_its_ends() -> None:
    track = cp.TRACK
    rubber = sum(_area(t) for t, _ in _triangles(PARTS.ground, colors3d.TRACK))
    oval = 2 * track.straight * track.width + pi * (track.outer_radius ** 2 - track.inner_radius ** 2)
    sprint = (track.sprint - track.straight) * track.width
    assert rubber == pytest.approx(oval + sprint, rel=0.01)
    x0, y0, x1, y1 = track.rect
    sx0, sy0, sx1, sy1 = track.sprint_rect
    for points, _ in _triangles(PARTS.ground, colors3d.TRACK):
        for x, y, _ in points:
            assert _inside(x, y, (min(x0, sx0), y0, max(x1, sx1), y1))
    # The lanes' lines, and the start and the finish 100 m apart across the straight.
    across = sorted({round(p[0][0], 3) for p, _ in _triangles(PARTS.marks) if all(sy0 - 0.1 <= y <= sy1 + 0.1 for _, y, _ in p)
                     and max(x for x, _, _ in p) - min(x for x, _, _ in p) < 0.5})
    start = sx0 + sports3d.SPRINT_START
    assert any(abs(x - (start - sports3d.LINE)) < 0.01 for x in across)
    assert any(abs(x - (start + 100 - sports3d.LINE)) < 0.01 for x in across)


def test_the_pitch_has_its_lines_and_a_goal_at_each_end_inside_the_track() -> None:
    track = cp.TRACK
    x0, y0, x1, y1 = track.field
    mx, my = track.middle
    goal = [p for points, _ in _triangles(PARTS.solid) for p in points
            if abs(p[1] - my) <= sports3d.GOAL[0] / 2 + 0.2 and _inside(p[0], p[1], track.rect)]
    ends = {round(x) for x, _, z in goal if z > sports3d.GOAL[1] - 0.2}
    assert ends == {round(x0), round(x1)}
    inner = (mx - track.straight / 2 - track.inner_radius, my - track.inner_radius,
             mx + track.straight / 2 + track.inner_radius, my + track.inner_radius)
    for x, _, _ in goal:
        assert inner[0] < x < inner[2]


def test_each_court_has_its_colors_lines_and_what_stands_on_it() -> None:
    nets = {"tennis": sports3d.TENNIS_NET, "volleyball": sports3d.VOLLEYBALL_NET[1]}
    for court in cp.COURTS:
        out_color, in_color = colors3d.COURT_COLORS[court.kind]
        play = sports3d.play_rect(court)
        surface = [t for t, _ in _triangles(PARTS.ground, out_color) if all(_inside(x, y, court.rect) for x, y, _ in t)]
        assert sum(_area(t) for t in surface) == pytest.approx((court.rect[2] - court.rect[0]) * (court.rect[3] - court.rect[1]))
        inner = [t for t, _ in _triangles(PARTS.inner, in_color) if all(_inside(x, y, play) for x, y, _ in t)]
        assert sum(_area(t) for t in inner) == pytest.approx(court.play[0] * court.play[1])
        standing = [p for points, _ in _triangles(PARTS.solid) for p in points if _inside(p[0], p[1], court.rect, 0.1)]
        assert standing, court.kind
        top = max(z for _, _, z in standing)
        middle = (play[1] + play[3]) / 2
        if court.kind in nets:
            net = [z for x, y, z in standing if abs(y - middle) < 1e-6]  # (the posts are off it)
            assert max(net) == pytest.approx(nets[court.kind])
        if court.kind == "tennis":
            assert top == pytest.approx(sports3d.FENCE_HIGH)
        if court.kind == "basketball":
            rim = sports3d.HOOP[0]
            rims = [y for x, y, z in standing if abs(z - rim) < 1e-6]
            assert min(rims) < middle < max(rims)  # one at each end
            assert top == pytest.approx(rim - 0.15 + sports3d.HOOP[2])


def test_a_tennis_court_is_walked_into_by_a_gate_in_its_fence() -> None:
    # M1c-7a: where campus_plan leaves its fence open (what the player walks
    # through), nothing is drawn; posts on both sides.
    fence = [p for tri, _ in _triangles(PARTS.solid, colors3d.CAMPUS_RAIL) for p in tri]
    for court in cp.COURTS:
        if court.kind != "tennis":
            continue
        x0, y0, x1, _ = court.rect
        middle = (x0 + x1) / 2
        on_side = [x for x, y, _ in fence if abs(y - y0) < 0.1 and x0 - 0.1 <= x <= x1 + 0.1]
        assert not [x for x in on_side if middle - 0.9 < x < middle + 0.9]
        assert any(middle - 1.1 < x <= middle - 0.9 for x in on_side) and any(middle + 0.9 <= x < middle + 1.1 for x in on_side)
