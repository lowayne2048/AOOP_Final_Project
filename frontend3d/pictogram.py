"""G3: the pictograms, as convex polygons of (across, up), the feet at 0:
the restroom signs' figures (the user's: the man an inverted triangle, the
woman in a trapezoid skirt; on the big map's signs, hallway3d, and on the
choosing screen's doors, menu3d), the choosing screen's walking man (a
round head, a body of a rectangle, two legs apart), and the running man
of the way out."""

from __future__ import annotations

from math import cos, pi, sin

Polygon = tuple[tuple[float, float], ...]

FIGURE_HIGH = 16.2  # a restroom figure, feet to the top of the head
WALKER_HIGH = 24.0  # the walking man


def circle(x: float, y: float, radius: float, sides: int = 20) -> Polygon:
    return tuple((x + radius * cos(2 * pi * side / sides), y + radius * sin(2 * pi * side / sides)) for side in range(sides))


def _legs(top: float, inner: float, outer: float) -> list[Polygon]:
    return [((-outer, top), (-inner, top), (-inner, 0.0), (-outer, 0.0)),
            ((inner, top), (outer, top), (outer, 0.0), (inner, 0.0))]


def restroom_figure(women: bool) -> list[Polygon]:
    """The figure on a restroom's sign (FIGURE_HIGH high)."""
    head = circle(0.0, 14.3, 1.9, 16)
    if women:  # a trapezoid: narrow at the shoulders, wide at the hem
        return [head, ((-1.6, 11.9), (1.6, 11.9), (3.9, 4.2), (-3.9, 4.2)), *_legs(4.4, 0.35, 1.5)]
    # an inverted triangle, the legs from under its point
    return [head, ((-3.6, 11.9), (3.6, 11.9), (0.0, 3.5)), *_legs(7.0, 0.3, 1.45)]


def walker(swing: float = 0.0) -> list[Polygon]:
    """The choosing screen's man (WALKER_HIGH high), facing out; ``swing``
    (-1..1): walking, one foot up (the left one, swing > 0) and that side's
    arm back, the other's forward (out to the side and up a little)."""
    bob = 0.35 * abs(swing)
    left_up, right_up = 1.6 * max(0.0, swing), 1.6 * max(0.0, -swing)
    spread = 0.5 * abs(swing)
    body = ((-3.0, 18.0 + bob), (3.0, 18.0 + bob), (3.0, 9.0 + bob), (-3.0, 9.0 + bob))
    arms = [((-5.0, 17.8 + bob), (-3.5, 17.8 + bob), (-3.5 - 0.6 * right_up, 10.5 + bob + right_up),
             (-5.0 - 0.6 * right_up, 10.5 + bob + right_up)),
            ((3.5, 17.8 + bob), (5.0, 17.8 + bob), (5.0 + 0.6 * left_up, 10.5 + bob + left_up),
             (3.5 + 0.6 * left_up, 10.5 + bob + left_up))]
    legs = [((-2.8, 8.6 + bob), (-0.35, 8.6 + bob), (-0.35 - spread, left_up), (-2.8 - spread, left_up)),
            ((0.35, 8.6 + bob), (2.8, 8.6 + bob), (2.8 + spread, right_up), (0.35 + spread, right_up))]
    return [circle(0.0, 21.2 + bob, 2.6), body, *arms, *legs]


def running_man() -> list[Polygon]:
    """The way out's man, running to the right (16 high)."""
    return [
        circle(2.4, 14.4, 1.8),
        ((-0.6, 12.4), (1.8, 12.8), (0.4, 7.0), (-1.8, 6.8)),  # the body, leaning on
        ((1.2, 12.4), (0.8, 11.2), (3.6, 9.6), (4.2, 10.8)),  # the arm ahead
        ((3.6, 9.6), (4.2, 10.8), (5.6, 12.2), (5.4, 13.2)),
        ((-0.2, 12.2), (0.0, 11.0), (-3.0, 10.0), (-3.2, 11.2)),  # the arm behind
        ((-3.0, 10.0), (-3.2, 11.2), (-4.6, 8.4), (-3.8, 8.0)),
        ((0.4, 7.4), (-1.4, 6.8), (2.2, 3.8), (3.4, 4.8)),  # the leg ahead
        ((2.2, 3.8), (3.4, 4.8), (4.4, 0.8), (3.2, 0.2)),
        ((-1.8, 7.0), (-0.2, 7.4), (-2.4, 3.2), (-3.6, 3.8)),  # the leg behind
        ((-2.4, 3.2), (-3.6, 3.8), (-6.0, 2.0), (-5.6, 0.8)),
    ]
