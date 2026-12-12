"""M1c-1: what grows and stands in the planters outside the ground floor
(floor_plan.FloorPlan.garden): flowers in grass, tall shrubs, bushes, trees
and the notice boards. Only seen: the planters are what is in the way.

Every shape is made here from triangles, the same each time (its own random
numbers, seeded by where it stands: the game's are not touched), and all of
them go in one node.
"""

from __future__ import annotations

from math import cos, pi, sin
from random import Random

from frontend3d.geometry import Mesh, Rgb
from frontend3d.world3d import to_world
from map_data import FP_FIXTURE_HEIGHTS, Fixture

EARTH = FP_FIXTURE_HEIGHTS["planter_earth"][1]  # px up: what they stand on

# Sizes in metres.
TREE_HEIGHT = (9.4, 11.0)  # over the ground: past the top floor's parapet
TRUNK = (0.17, 0.11)  # its radius at the foot, at the top
SHRUB_HEIGHT = (2.0, 2.6)
SHRUB_RADIUS = 0.38
GRASS_PER_M2, FLOWERS_PER_M2 = 42, 13
GRASS_HEIGHT = (0.16, 0.32)
BLADE = 0.04  # half a blade's width at its foot

LEAVES: tuple[Rgb, ...] = ((118, 178, 84), (136, 194, 96), (102, 164, 82))
SHRUB: Rgb = (104, 170, 84)
BUSH: Rgb = (110, 168, 88)
GRASS: tuple[Rgb, ...] = ((92, 152, 70), (110, 170, 80), (80, 136, 66))
FLOWERS: tuple[Rgb, ...] = ((244, 214, 72), (248, 226, 104), (246, 244, 236))
BARK: Rgb = (156, 124, 94)
BOARD, BOARD_FRAME, BOARD_FOOT = (238, 238, 234), (150, 156, 164), (150, 156, 164)
PAPERS: tuple[Rgb, ...] = ((250, 250, 246), (246, 226, 150), (190, 216, 236), (240, 190, 180))


def garden_mesh(things) -> Mesh:
    mesh = Mesh("garden")
    for thing in things:
        x, y, width, depth = thing.rect
        random = Random(f"{thing.kind} {x} {y}")
        _SHAPES[thing.kind](mesh, thing, random)
    return mesh


def _middle(thing: Fixture):
    x, y, width, depth = thing.rect
    return to_world(x + width / 2, y + depth / 2, EARTH)


def _tree(mesh: Mesh, thing: Fixture, random: Random) -> None:
    """Leaves from over the walkway's headroom to past the top floor's
    parapet, in three tiers, on boughs from the trunk."""
    x, y, ground = _middle(thing)
    top = random.uniform(*TREE_HEIGHT)
    foot, neck = TRUNK
    fork = 3.0
    mesh.lathe((x, y, ground), [(0, foot * 1.4), (0.3, foot), (fork, foot * 0.85), (top - 2.0, neck)], BARK, 8)
    turn = random.uniform(0, 2 * pi)
    for tier, (height, parts, out, size) in enumerate(
        ((4.5, 5, 1.10, 0.95), ((4.5 + top - 1.4) / 2, 5, 0.95, 1.05), (top - 1.4, 3, 0.45, 0.95))
    ):
        for part in range(parts):
            angle = turn + 0.6 * tier + 2 * pi * part / parts
            reach = out * random.uniform(0.9, 1.1)
            at = (x + reach * cos(angle), y + reach * sin(angle), height + random.uniform(-0.3, 0.3))
            across = size * random.uniform(0.9, 1.0)
            if tier == 0:  # a bough to it
                mesh.limb((x, y, fork + 0.1), at, 0.07, BARK)
            mesh.ball(at, (across, across * random.uniform(0.9, 1.1)), LEAVES[(part + tier) % 3], random)


def _shrub(mesh: Mesh, thing: Fixture, random: Random) -> None:
    height = random.uniform(*SHRUB_HEIGHT)
    shape = ((0, 0.75), (0.12, 0.95), (0.3, 1.0), (0.5, 0.92), (0.7, 0.72), (0.86, 0.45), (1.0, 0.04))
    rings = [(height * up, SHRUB_RADIUS * out) for up, out in shape]
    mesh.lathe(_middle(thing), rings, SHRUB, 10, 0.07, random)


def _bush(mesh: Mesh, thing: Fixture, random: Random) -> None:
    x, y, ground = _middle(thing)
    for at, size in ((-0.36, 0.40), (0.34, 0.44), (0.0, 0.52)):
        mesh.ball((x + at, y + random.uniform(-0.08, 0.08), ground + size * 0.55), (size, size * 0.85), BUSH, random)


def _flowers(mesh: Mesh, thing: Fixture, random: Random) -> None:
    """Grass all over the bed (its edge left clear), flowers in it."""
    x, y, width, depth = thing.rect
    clear = 8
    area = (width - 2 * clear) * (depth - 2 * clear) / 2500

    def somewhere():
        return to_world(
            random.uniform(x + clear, x + width - clear), random.uniform(y + clear, y + depth - clear), EARTH
        )

    for _ in range(round(area * GRASS_PER_M2)):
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
    for _ in range(round(area * FLOWERS_PER_M2)):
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
    "tree": _tree,
    "shrub": _shrub,
    "bush": _bush,
    "flowers": _flowers,
    "notice_board": _notice_board,
}
