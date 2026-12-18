"""M1c-6a: draw the campus (campus_plan) from above, to check it against
the user's drawing. The names are on this drawing only.

    .venv/bin/python tools/campus_map.py OUT.png [--scale 3]
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

import campus_plan as cp  # noqa: E402

FONT = ROOT / "assets" / "fonts" / "NotoSansTC-VF.ttf"
MARGIN = 30
PAPER, PAVED, LAWN, ECO = (246, 244, 238), (222, 218, 206), (196, 222, 172), (160, 200, 140)
BUILDING, COURTYARD, HOME, SHED = (205, 198, 186), (232, 232, 228), (236, 196, 150), (190, 184, 172)
COURT, TRACK, FIELD, POND = (150, 185, 210), (196, 110, 80), (140, 190, 110), (150, 190, 215)
TREE, WALL, INK, LINE = (80, 140, 70), (120, 80, 60), (30, 30, 30), (255, 255, 255)


def draw(scale: float = 3.0, outings: bool = False) -> pygame.Surface:
    pygame.init()
    x0, y0, x1, y1 = cp.CAMPUS
    width, height = round((x1 - x0) * scale) + 2 * MARGIN, round((y1 - y0) * scale) + 2 * MARGIN + 20
    image = pygame.Surface((width, height))
    image.fill(PAPER)
    small = pygame.font.Font(str(FONT), max(10, round(4.3 * scale)))

    def at(x: float, y: float) -> tuple[int, int]:
        return (MARGIN + round((x - x0) * scale), MARGIN + round((y1 - y) * scale))

    def rect(r) -> pygame.Rect:
        (ax, ay), (bx, by) = at(r[0], r[3]), at(r[2], r[1])
        return pygame.Rect(ax, ay, bx - ax, by - ay)

    def label(r, text: str) -> None:
        box = rect(r)
        lines = text.split("\n")
        for i, line in enumerate(lines):
            shown = small.render(line, True, INK)
            image.blit(shown, shown.get_rect(center=(box.centerx, box.centery + (i - (len(lines) - 1) / 2) * small.get_height())))

    pygame.draw.rect(image, PAVED, rect(cp.CAMPUS))
    for name, area in cp.LAWNS:
        pygame.draw.rect(image, ECO if name == "生態區" else LAWN, rect(area))
    pygame.draw.polygon(image, LAWN, [at(*p) for p in cp.POND_LAWN])
    pygame.draw.lines(image, PAVED, True, [at(*p) for p in cp.pond_path()], max(1, round(2 * scale)))
    pygame.draw.polygon(image, POND, [at(*p) for p in cp.pond_outline()])
    pygame.draw.rect(image, SHED, rect(cp.PARKING), 1)
    label(cp.PARKING, "停車場")

    track = cp.TRACK
    radius_out, radius_in = round(track.outer_radius * scale), round(track.inner_radius * scale)
    pygame.draw.rect(image, TRACK, rect(track.sprint_rect))
    pygame.draw.rect(image, TRACK, rect(track.rect), border_radius=radius_out)
    tx0, ty0, tx1, ty1 = track.rect
    pygame.draw.rect(image, FIELD, rect((tx0 + track.width, ty0 + track.width, tx1 - track.width, ty1 - track.width)), border_radius=radius_in)
    pygame.draw.rect(image, LINE, rect(track.field), 1)
    for lane in range(1, track.lanes):
        y = track.south + lane * track.lane_width
        pygame.draw.line(image, (235, 200, 185), at(track.sprint_rect[0], y), at(track.sprint_rect[2], y), 1)
    label(track.field, "300 m 跑道")

    for court in cp.COURTS:
        pygame.draw.rect(image, COURT, rect(court.rect))
        cx, cy = (court.rect[0] + court.rect[2]) / 2, (court.rect[1] + court.rect[3]) / 2
        w, h = court.play
        pygame.draw.rect(image, LINE, rect((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)), 1)
        pygame.draw.line(image, LINE, at(cx - w / 2, cy), at(cx + w / 2, cy), 1)

    for building in cp.BUILDINGS:
        color = {"courtyard": COURTYARD, "tower": COURTYARD, "shed": SHED}.get(building.kind, BUILDING)
        for part in building.parts:
            pygame.draw.rect(image, color, rect(part))
            pygame.draw.rect(image, (110, 105, 95), rect(part), 1)
        if building.passage:
            pygame.draw.rect(image, PAVED, rect(building.passage))
    towers = [b.parts[0] for b in cp.BUILDINGS if b.kind == "tower"]
    for building in cp.BUILDINGS:
        part = building.parts[0]
        if building.kind == "tower":  # beside it, on the building it stands on
            label((part[2], part[1], part[2] + 24, part[3]), building.name)
        elif max(part[2] - part[0], part[3] - part[1]) < 14:  # too small: beside it
            label((part[2], part[1], part[2] + 16, part[3]), building.name)
        else:
            name = building.name if part[2] - part[0] >= 14 else "\n".join(building.name[:4])
            tower = next((t for t in towers if cp.overlap(t, part)), None)
            label((part[0], part[1], tower[0], part[3]) if tower else part, name)
    pygame.draw.rect(image, PAVED, rect(cp.home_front()))
    pygame.draw.rect(image, HOME, rect(cp.home_rect()))
    label(cp.home_rect(), "本棟")

    for spot in (*cp.TREE_ROWS, *cp.TREE_PITS, *cp.TREES):
        pygame.draw.circle(image, TREE, at(*spot), max(2, round(1.8 * scale)))
    for x, y in cp.TREE_PITS:
        half = cp.TREE_PIT / 2
        pygame.draw.rect(image, (120, 100, 80), rect((x - half, y - half, x + half, y + half)), 1)

    pygame.draw.rect(image, WALL, rect(cp.CAMPUS), 3)
    for gate in cp.GATES:
        pygame.draw.line(image, PAPER, at(gate.x0, gate.y), at(gate.x1, gate.y), 5)
        shown = small.render(gate.name, True, INK)
        x, y = at((gate.x0 + gate.x1) / 2, gate.y)
        image.blit(shown, shown.get_rect(center=(x, y + (14 if gate.y == y0 else -14))))
    if outings:  # M5-3c: where the home building's pupils go, and by what way
        for outing in cp.OUTINGS:
            pygame.draw.rect(image, (230, 60, 60), rect(outing.area).inflate(4, 4), 2)
            for door in outing.doors:
                pygame.draw.lines(image, (230, 60, 60), False, [at(*spot) for spot in cp.outing_route(door, outing)], 2)
    pygame.draw.line(image, INK, (MARGIN, height - 18), (MARGIN + round(50 * scale), height - 18), 2)
    image.blit(small.render("50 m", True, INK), (MARGIN + round(50 * scale) + 6, height - 28))
    return image


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("out")
    parser.add_argument("--scale", type=float, default=3.0, help="px per metre")
    parser.add_argument("--outings", action="store_true", help="M5-3c: the pupils' routes out")
    args = parser.parse_args()
    pygame.image.save(draw(args.scale, args.outings), args.out)


if __name__ == "__main__":
    main()
