"""G4-1: the gut the urgency fills (frontend3d/colon3d.py)."""

from __future__ import annotations

import pytest

from frontend3d import colon3d
from frontend3d.colon3d import gut, slime_widths


@pytest.fixture(autouse=True)
def _fresh_gut():
    gut.cache_clear()
    colon3d.slime_line.cache_clear()
    yield
    gut.cache_clear()
    colon3d.slime_line.cache_clear()


def test_at_100_the_slime_is_out_of_the_anus_and_no_further() -> None:
    """G4-1.1 (the user): at 100% past the anus."""
    gut_points, points = len(gut()[0]), len(colon3d.slime_line()[0])
    assert colon3d.slime_reach(1.0) == points == colon3d.slime_reach(1.4)
    out = colon3d.slime_line()[0][-1]
    assert out[1] - gut()[0][-1][1] >= 8  # out, down (px)
    assert colon3d.slime_reach(0.9) < gut_points  # (not out before then)
    assert colon3d.slime_reach(0.25) < colon3d.slime_reach(0.5) < colon3d.slime_reach(0.75) < gut_points
    start = colon3d.slime_reach(0.0)
    assert abs(colon3d.slime_reach(0.5) - (start + points) / 2) <= 1


def test_at_0_the_slime_is_already_up_to_the_top_right_bend() -> None:
    """G4-2 (the user): from where the transverse colon turns into the
    descending colon (the top right corner), to keep the player on edge."""
    line = colon3d.slime_line()[0]
    filled = line[: colon3d.slime_reach(0.0)]
    head = filled[-1]
    assert head[0] > 95 and head[1] < 30  # the top right corner
    assert len(filled) > 0.45 * len(line)  # (about half the gut already)
    assert not any(x > 95 and y > 40 for x, y in filled)  # not down the descending colon
    assert colon3d.slime_reach(0.05) > colon3d.slime_reach(0.0)


def test_the_rectum_ends_in_a_thin_anal_canal() -> None:
    """G4-1.1 (the user): the thin bit at the anus is drawn."""
    line, _, plain = gut()
    canal = round(colon3d.CANAL_PX / colon3d.STEP_PX)
    rectum = plain[-canal - 4]
    assert all(width <= 3.3 for width in plain[-(canal - round(colon3d.NECK_PX / colon3d.STEP_PX)) :])
    assert rectum > 2 * 3.3
    assert line[-1][1] - line[-canal][1] >= 0.8 * colon3d.CANAL_PX  # (nearly) straight down


def test_the_slime_stays_inside_the_gut() -> None:
    line, pouched, _ = gut()
    everywhere = slime_widths(len(colon3d.slime_line()[0]))
    for slime, wall in zip(everywhere, pouched):  # (the gut's, not out of it)
        assert slime + 1.4 < wall  # its edge too
    xs, ys = [x for x, _ in colon3d.slime_line()[0]], [y for _, y in colon3d.slime_line()[0]]
    assert 0 <= min(xs) and max(xs) <= colon3d.SIZE[0]
    assert 0 <= min(ys) and max(ys) + colon3d.DROP_PX <= colon3d.SIZE[1]


def test_the_gut_bulges_in_pouches_but_not_at_the_rectum() -> None:
    line, pouched, plain = gut()
    swells = [p / w for p, w in zip(pouched, plain)]
    middle = swells[: len(swells) // 2]
    assert max(middle) > 1.15 and min(middle) < 0.85
    assert all(s == 1.0 for s in swells[round(0.95 * len(swells)) :])


def test_the_gut_is_lopsided() -> None:
    """The user: a little lopsided, as the cartoon colon."""
    line, _, plain = gut()
    caecum, descending = plain[0], plain[round(0.75 * len(plain))]
    assert caecum > 1.3 * descending
    top = min(line, key=lambda point: point[1])
    assert top[0] > colon3d.SIZE[0] / 2  # the corner up on the right is the higher
    left = min((p for p in line if p[0] < 40), key=lambda point: point[1])
    assert left[1] > top[1] + 4
    across = [y for x, y in line if 45 <= x <= 60 and y < 40]  # the middle of the transverse colon sags
    assert across and min(across) > left[1]
