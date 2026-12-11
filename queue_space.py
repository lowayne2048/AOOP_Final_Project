"""The room lines of people take up (R1d-3c, V5 only).

A line runs from its stall door back to just behind the last person in it,
a body wide. Walking through it means squeezing between two people waiting
their turn, which people only do when there is no other way (a very full
room): A* (walk_grid) is told it costs much more to walk there than
anywhere else, so it goes round a line whenever it can and through it when
it cannot.
"""

from __future__ import annotations

from collections.abc import Iterable

import pygame

from npc import NPC
from restroom_layout import QueueLine
from stall_queue import StallQueue

# Walking through a line costs this many times more per pixel (on top of
# the pixel itself): across one (a body, 25 px) about 4 m of walking round.
LINE_COST = 16.0
# Half the width of a line: half a body across the shoulders (the widest
# body), so walking beside a line costs nothing.
LINE_HALF_WIDTH = 13


def _rect_between(a: tuple[float, float], b: tuple[float, float]) -> pygame.Rect:
    left, right = sorted((a[0], b[0]))
    top, bottom = sorted((a[1], b[1]))
    return pygame.Rect(round(left), round(top), round(right - left), round(bottom - top))


class QueueSpace:
    """Collects, from the lines as they stand now, the room each takes up."""

    def __init__(self, queues: Iterable[StallQueue]) -> None:
        self._queues = list(queues)

    def rects(self) -> list[pygame.Rect]:
        """Every line with someone in it: from its stall front to behind its
        last place, ``LINE_HALF_WIDTH`` either side of it."""
        rects = []
        for queue in self._queues:
            if len(queue) == 0:
                continue
            rects.append(self.rect_of(queue.line, queue.spot(len(queue) - 1)))
        return rects

    @staticmethod
    def rect_of(line: QueueLine, last: tuple[float, float]) -> pygame.Rect:
        """The room a line takes up from its stall front back to behind the
        place ``last``."""
        level = line.across(line.head)
        door = line.point(line.along(line.front), level - LINE_HALF_WIDTH)
        back = line.point(line.along(last) + NPC.SIZE // 2, level + LINE_HALF_WIDTH)
        return _rect_between(door, back)

    def contains(self, point: tuple[float, float]) -> bool:
        return any(rect.collidepoint(round(point[0]), round(point[1])) for rect in self.rects())


__all__ = ["LINE_COST", "LINE_HALF_WIDTH", "QueueSpace"]
