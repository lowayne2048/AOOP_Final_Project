"""M1c-1: what grows and stands in the planters outside the ground floor
(floor_plan.FloorPlan.garden): flowers in grass, low bushes and the notice
boards (M1c-6f: no trees nor tall shrubs; the campus has its trees). Only seen: the planters are what is in the way.

Every shape is made here from triangles, the same each time (its own random
numbers, seeded by where it stands: the game's are not touched), and all of
them go in one node.
"""

from __future__ import annotations

from math import cos, pi, sin
from random import Random

from frontend3d.colors3d import (
    GARDEN_BOARD as BOARD,
    GARDEN_BOARD_FOOT as BOARD_FOOT,
    GARDEN_BOARD_FRAME as BOARD_FRAME,
    GARDEN_BUSH as BUSH,
    GARDEN_FLOWERS as FLOWERS,
    GARDEN_GRASS as GRASS,
    GARDEN_PAPERS as PAPERS,
)
from frontend3d.geometry import Mesh, Rgb, run_steps
from frontend3d.world3d import to_world
from map_data import FP_FIXTURE_HEIGHTS, Fixture

EARTH = FP_FIXTURE_HEIGHTS["planter_earth"][1]  # px up: what they stand on

# Sizes in metres.
GRASS_PER_M2, FLOWERS_PER_M2 = 42, 13
GRASS_HEIGHT = (0.16, 0.32)
BLADE = 0.04  # half a blade's width at its foot
TUFTS_PER_STEP = 200  # B7: of a bed of flowers made a piece at a time (garden_steps)


def garden_mesh(things) -> Mesh:
    return run_steps(garden_steps(things))


def garden_steps(things):
    """B7: ``garden_mesh`` a thing at a time (a generator)."""
    mesh = Mesh("garden")
    for thing in things:
        x, y, width, depth = thing.rect
        random = Random(f"{thing.kind} {x} {y}")
        drawn = _SHAPES[thing.kind](mesh, thing, random)
        if drawn is not None:  # (a bed of flowers: a generator of its own)
            yield from drawn
        yield
    return mesh


def _middle(thing: Fixture):
    x, y, width, depth = thing.rect
    return to_world(x + width / 2, y + depth / 2, EARTH)


def _bush(mesh: Mesh, thing: Fixture, random: Random) -> None:
    x, y, ground = _middle(thing)
    # Along its rect's long side (M1c-7: the campus's planters running
    # north and south have them lying that way).
    along_y = thing.rect[3] > thing.rect[2]
    # M1c-6f: about 0.6 m over the earth (the user: low).
    for at, size in ((-0.31, 0.34), (0.29, 0.37), (0.0, 0.44)):
        off = random.uniform(-0.08, 0.08)
        bx, by = (x + off, y - at) if along_y else (x + at, y + off)
        mesh.ball((bx, by, ground + size * 0.55), (size, size * 0.85), BUSH, random)


def _flowers(mesh: Mesh, thing: Fixture, random: Random):
    """Grass all over the bed (its edge left clear), flowers in it. B7: a
    generator, it yields every TUFTS_PER_STEP tufts or flowers."""
    x, y, width, depth = thing.rect
    clear = 8
    area = (width - 2 * clear) * (depth - 2 * clear) / 2500

    def somewhere():
        return to_world(
            random.uniform(x + clear, x + width - clear), random.uniform(y + clear, y + depth - clear), EARTH
        )

    for count in range(1, round(area * GRASS_PER_M2) + 1):
        if count % TUFTS_PER_STEP == 0:
            yield
        px, py, pz = somewhere()
        color = random.choice(GRASS)
        for _ in range(3):  # blades, seen from both sides
            angle, lean = random.uniform(0, 2 * pi), random.uniform(0.02, 0.10)
            height = random.uniform(*GRASS_HEIGHT)
            dx, dy = BLADE * cos(angle), BLADE * sin(angle)
            tip = (px - dy / BLADE * lean, py + dx / BLADE * lean, pz + height)
            near, far = (px - dx, py - dy, pz), (px + dx, py + dy, pz)
            mesh.flat((near, far, tip), color, (0, 0, 1))
            mesh.flat((far, near, tip), color, (0, 0, 1))
    for count in range(1, round(area * FLOWERS_PER_M2) + 1):
        if count % TUFTS_PER_STEP == 0:
            yield
        px, py, pz = somewhere()
        color = random.choice(FLOWERS)
        size, top = random.uniform(0.045, 0.065), pz + random.uniform(0.24, 0.36)
        sides = [(px + size, py, top), (px, py + size, top), (px - size, py, top), (px, py - size, top)]
        for a, b in zip(sides, sides[1:] + sides[:1]):
            mesh.flat((a, b, (px, py, top + size * 0.6)), color)
            mesh.flat((b, a, (px, py, top - size * 0.8)), color)


def _notice_board(mesh: Mesh, thing: Fixture, random: Random) -> None:
    """On two posts, its face to the building (the map's up, +y)."""
    x, y, width, depth = thing.rect
    left, back, ground = to_world(x, y + depth, EARTH)
    right, front, _ = to_world(x + width, y, EARTH)
    low, high = ground + 0.75, ground + 2.05
    for post in (left + 0.04, right - 0.10):
        mesh.box((post, back, ground), (post + 0.06, front, low), BOARD_FOOT)
    mesh.box((left, back, low), (right, front, high), BOARD_FRAME)
    mesh.box((left + 0.06, front, low + 0.06), (right - 0.06, front + 0.01, high - 0.06), BOARD)
    at = left + 0.25
    while at < right - 0.5:
        w, h = random.choice(((0.21, 0.30), (0.30, 0.42), (0.30, 0.21)))
        bottom = random.uniform(low + 0.15, high - 0.15 - h)
        mesh.box((at, front + 0.01, bottom), (at + w, front + 0.016, bottom + h), random.choice(PAPERS))
        at += w + random.uniform(0.10, 0.22)


_SHAPES = {
    "bush": _bush,
    "flowers": _flowers,
    "notice_board": _notice_board,
}
