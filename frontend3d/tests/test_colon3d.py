"""G4-1: the gut the urgency fills (frontend3d/colon3d.py); G4-3: it moves."""

from __future__ import annotations

from math import inf

import pytest

from frontend3d import colon3d
from frontend3d.colon3d import DROP_PX, MOST_FILL, OPEN_AT, OPEN_S, Peristalsis, Shake, Sphincter, Tremble, pose, shape, walls


@pytest.fixture(autouse=True)
def _fresh_gut():
    shape.cache_clear()
    yield
    shape.cache_clear()


def test_by_100_the_slime_is_through_the_anal_canal_and_only_from_97_in_it() -> None:
    """G4-1.1 (the user): at 100% to the anus; G4-6 (the user): it comes to
    the anal canal at 97% and is through it at 100%."""
    gut = shape()
    assert colon3d.slime_reach(1.0) == gut.gut == colon3d.slime_reach(1.4)
    assert colon3d.slime_reach(OPEN_AT) == gut.canal
    assert colon3d.slime_reach(0.9) < gut.canal  # (not in the canal before then)
    assert gut.canal < colon3d.slime_reach(0.985) < gut.gut
    assert colon3d.slime_reach(0.25) < colon3d.slime_reach(0.5) < colon3d.slime_reach(0.75) < gut.canal
    start = colon3d.slime_reach(0.0)
    assert abs(colon3d.slime_reach(OPEN_AT / 2) - (start + gut.canal) / 2) <= 1
    at_100 = pose(gut, 1.0, opening=1.0)
    assert at_100.out_px == 0 and at_100.head == gut.gut - 1 and at_100.ahead_px == 0


def test_over_100_the_slime_comes_out_of_the_anus_as_one_strand() -> None:
    """G4-6 (the user): over 100% it comes out of the anus, further the
    more over (DROP_PX at the most); G4-6.1 (the user): one strand as wide
    as at the anus, not a drop on a thread."""
    gut = shape()
    anus = gut.line[gut.gut - 1]
    little, most = pose(gut, 1.01, opening=1.0), pose(gut, MOST_FILL, opening=1.0)
    assert 0 < little.out_px < most.out_px == pytest.approx(DROP_PX)
    assert pose(gut, 2.0, opening=1.0).out_px == pytest.approx(DROP_PX)
    x, y, ux, uy, across, along = most.head_blob(gut)
    assert uy > 0.9  # (down)
    assert (x - anus[0]) * ux + (y - anus[1]) * uy == pytest.approx(DROP_PX)
    width = most.slime[gut.gut - 1]
    assert across == along == width > 0  # (its end round, as wide as the strand)
    out = most.slime[gut.gut:]
    assert out[0] == width and all(w in (0.0, width) for w in out)  # (never thinner)
    strand = [w for w in out if w]
    assert out[: len(strand)] == strand and (len(strand) + 1) * colon3d.STEP_PX > DROP_PX  # (in one piece, all the way)
    shorter = [w for w in little.slime[gut.gut:] if w]
    assert len(shorter) < len(strand) and little.head_blob(gut)[5] == pytest.approx(little.out_px)
    assert not any(pose(gut, 1.0, opening=1.0).slime[gut.gut:])


def test_out_of_the_anus_it_can_go_back_in() -> None:
    """G4-3 (the user): out, the slime can go back in again."""
    gut = shape()
    assert pose(gut, MOST_FILL, opening=1.0).out_px > 0
    back = pose(gut, 0.92, opening=1.0)
    assert back.out_px == 0 and back.head < gut.gut - 1
    assert back.ahead_px <= (gut.gut - 1 - back.head) * colon3d.STEP_PX  # (its head not out)


def test_at_0_the_slime_is_already_up_to_the_top_right_bend() -> None:
    """G4-2 (the user): from where the transverse colon turns into the
    descending colon (the top right corner), to keep the player on edge."""
    line = shape().line
    filled = line[: colon3d.slime_reach(0.0)]
    head = filled[-1]
    assert head[0] > 95 and head[1] < 30  # the top right corner
    assert len(filled) > 0.45 * len(line)  # (about half the gut already)
    assert not any(x > 95 and y > 40 for x, y in filled)  # not down the descending colon
    assert colon3d.slime_reach(0.05) > colon3d.slime_reach(0.0)


def test_the_rectum_ends_in_a_thin_anal_canal() -> None:
    """G4-1.1 (the user): the thin bit at the anus is drawn."""
    gut = shape()
    line, plain = gut.line[: gut.gut], gut.plain
    canal = round(colon3d.CANAL_PX / colon3d.STEP_PX)
    rectum = plain[-canal - 4]
    assert all(width <= 3.3 for width in plain[-(canal - round(colon3d.NECK_PX / colon3d.STEP_PX)) :])
    assert rectum > 2 * 3.3
    assert line[-1][1] - line[-canal][1] >= 0.8 * colon3d.CANAL_PX  # (nearly) straight down


def test_the_slime_is_as_wide_as_the_gut_round_it() -> None:
    """G4-3 (the user): the slime fatter in the pouches, thinner between
    them, swelling with the wave; and always inside the gut."""
    gut = shape()
    still = colon3d.pose(gut, 0.5)
    for k in range(3, 8):  # (pouches all full of it)
        start, stop = gut.spans[k]
        middle = max(range(start, stop), key=lambda i: gut.rest[i])
        assert still.slime[middle] > 1.25 * still.slime[start]
    wave = Peristalsis(len(gut.spans), None)
    wave.wave()
    wave.tick(3 * wave.lag_s + wave.pouch_s / 2)  # (the fourth pouch at its fullest)
    start, stop = gut.spans[3]
    swollen = colon3d.pose(gut, 0.5, wave.swells())
    assert all(swollen.slime[i] >= still.slime[i] for i in range(start, stop))
    assert max(swollen.slime[i] - still.slime[i] for i in range(start, stop)) > 2
    for now in (still, swollen, colon3d.pose(gut, 0.98, opening=0.5), colon3d.pose(gut, 1.0, wave.swells(), 1.0)):
        assert all(slime < wall for slime, wall in zip(now.slime, now.walls))
    xs, ys = [x for x, _ in gut.line], [y for _, y in gut.line]
    assert 0 <= min(xs) and max(xs) <= colon3d.SIZE[0]
    assert 0 <= min(ys) and max(ys) <= colon3d.SIZE[1]


def test_one_pouch_after_another_swells_and_shrinks_and_the_gut_is_still_again() -> None:
    """G4-3 (the user): a pouch swells and shrinks again as the next one
    swells, from the caecum on."""
    gut = shape()
    wave = Peristalsis(len(gut.spans), None)
    assert wave.swells() == () and walls(gut, wave.swells()) == list(gut.rest)
    wave.wave()
    fullest, seen = [], set()
    while wave.active:
        wave.tick(0.025)
        swells = wave.swells()
        if not swells:
            break
        top = max(swells)
        assert [s for s in swells if s == top] == [top]  # (one at its fullest)
        assert sum(1 for s in swells if s > 0) <= 3
        fullest.append(swells.index(top))
        seen.update(k for k, s in enumerate(swells) if s > 0.95)
    assert fullest == sorted(fullest) and seen == set(range(len(gut.spans)))
    assert walls(gut, wave.swells()) == list(gut.rest)
    # (for now one by itself every WAVE_EVERY_S)
    every = Peristalsis(len(gut.spans))
    every.tick(colon3d.WAVE_EVERY_S - 0.01)
    assert not every.active
    every.tick(0.02)
    assert every.active
    # G4-3.1 (the user): twice as fast as at first
    assert every.length_s() <= 0.5 * ((len(gut.spans) - 1) * 0.3 + 0.6)


def test_a_new_wave_can_start_before_the_last_is_through() -> None:
    """G4-3.1 (the user): a bad cramp, one wave on another's heels."""
    gut = shape()
    wave = Peristalsis(len(gut.spans), None)
    wave.wave()
    wave.tick(0.6 * wave.length_s())
    wave.wave()
    wave.tick(0.1)
    swells = wave.swells()
    going = [k for k, s in enumerate(swells) if s > 0]
    assert going[0] <= 1 and going[-1] >= 0.5 * len(gut.spans)  # (two places at once)
    assert any(swells[k] == 0 for k in range(going[0], going[-1]))  # (still between them)
    wave.tick(0.5 * wave.length_s())  # (the first through; the second goes on)
    assert wave.active and len(wave.waves) == 1
    wave.tick(0.5 * wave.length_s())
    assert not wave.active and wave.swells() == ()


def test_the_anus_opens_from_97_all_the_way_in_a_second_and_shuts_below_it() -> None:
    """G4-3 (the user): a ring of muscle that opens for the slime; G4-6
    (the user): from 97% on, a second to open all the way."""
    gut = shape()
    anus = Sphincter()
    assert OPEN_S == pytest.approx(1.0) and OPEN_AT == pytest.approx(0.97)
    assert anus.tick(1.0, 0.96) == 0.0
    assert 0 < anus.tick(OPEN_S / 3, OPEN_AT) < 0.5  # (not all at once)
    assert anus.tick(OPEN_S, OPEN_AT) == 1.0
    shut, open_ = walls(gut, opening=0.0), walls(gut, opening=1.0)
    assert open_[gut.gut - 1] >= 1.8 * shut[gut.gut - 1]
    assert open_[: gut.canal] == shut[: gut.canal]
    assert anus.tick(OPEN_S / 2, 0.96) == pytest.approx(0.5)
    assert anus.tick(OPEN_S, 0.96) == 0.0


def test_inside_a_turn_the_gut_does_not_fold_over() -> None:
    """G4-3: the inside of a turn no further than its middle (else the
    pouches, swelling, stick out of it)."""
    gut = shape()
    wave = Peristalsis(len(gut.spans), None)
    wave.wave()
    for _ in range(round(wave.length_s() / 0.1) + 1):
        wave.tick(0.1)
        wall = walls(gut, wave.swells(), 1.0)
        for side in (0, 1):
            last = None
            for i in range(gut.gut):
                (x, y), (nx, ny), sign = gut.line[i], gut.normals[i], 1 - 2 * side
                width = min(wall[i] + colon3d.RIM_PX, gut.room[i][side])
                edge = (x + sign * nx * width, y + sign * ny * width)
                if last is not None:  # (its edge goes on along the gut, never back)
                    assert (edge[0] - last[0]) * ny - (edge[1] - last[1]) * nx > -0.3
                last = edge
    assert any(left < inf or right < inf for left, right in gut.room)


def test_running_the_gut_buzzes_as_a_phone_and_it_stops_after() -> None:
    """G4-3 (the user): running, the whole gut shakes; G4-3.1: buzzing as
    a phone does, not swinging."""
    shake = Shake()
    assert shake.tick(1.0, False) == (0.0, 0.0, 0.0)
    moves = [shake.tick(1 / 60, True) for _ in range(60)]
    assert len(set(moves)) > 30
    for across, down, tilt in moves:
        assert abs(across) <= colon3d.BUZZ_PX and abs(down) <= colon3d.BUZZ_PX and tilt == 0
    assert max(abs(down) for _, down, _ in moves) > 0.8 * colon3d.BUZZ_PX
    for axis in (0, 1):  # (back and forth nearly every moment)
        flips = sum(1 for a, b in zip(moves, moves[1:]) if a[axis] * b[axis] < 0)
        assert flips > 0.4 * len(moves)
    after = [shake.tick(1 / 60, False) for _ in range(round(colon3d.SETTLE_S * 60))]
    assert after[-1] == (0.0, 0.0, 0.0)


def test_in_an_omen_the_gut_trembles_a_little_in_bursts_and_is_still_after() -> None:
    """G4-7 (the user): before a cramp the gut trembles a little (less than
    the buzz of running), on and off."""
    tremble = Tremble()
    assert tremble.tick(1.0, False) == (0.0, 0.0, 0.0)
    moves = [tremble.tick(1 / 120, True) for _ in range(240)]
    still = [move == (0.0, 0.0, 0.0) for move in moves]
    assert 0.3 < sum(still) / len(still) < 0.7  # (in bursts)
    for across, down, tilt in moves:
        assert abs(across) <= colon3d.TREMBLE_PX and abs(down) <= colon3d.TREMBLE_PX and tilt == 0
    assert colon3d.TREMBLE_PX < colon3d.BUZZ_PX
    assert max(max(abs(a), abs(d)) for a, d, _ in moves) > 0.6 * colon3d.TREMBLE_PX
    flips = sum(1 for a, b in zip(moves, moves[1:]) if a[0] * b[0] < 0)
    assert flips >= 8  # (to and fro, not a swing)
    assert tremble.tick(1 / 60, False) == (0.0, 0.0, 0.0)


def test_the_gut_bulges_in_pouches_but_not_at_the_rectum() -> None:
    gut = shape()
    swells = [p / w for p, w in zip(gut.rest, gut.plain)]
    middle = swells[: len(swells) // 2]
    assert max(middle) > 1.15 and min(middle) < 0.85
    assert all(s == 1.0 for s in swells[round(0.95 * len(swells)) :])


def test_the_gut_is_lopsided() -> None:
    """The user: a little lopsided, as the cartoon colon."""
    gut = shape()
    line, plain = gut.line[: gut.gut], gut.plain
    caecum, descending = plain[0], plain[round(0.75 * len(plain))]
    assert caecum > 1.3 * descending
    top = min(line, key=lambda point: point[1])
    assert top[0] > colon3d.SIZE[0] / 2  # the corner up on the right is the higher
    left = min((p for p in line if p[0] < 40), key=lambda point: point[1])
    assert left[1] > top[1] + 4
    across = [y for x, y in line if 45 <= x <= 60 and y < 40]  # the middle of the transverse colon sags
    assert across and min(across) > left[1]
