"""M1c-6a: the campus round the home building, as the user laid it out
(2026-12-18, NOTES.md; the drawing C:\\AOOP3D\\shots\\M1c6_campus_final.png).

Only data: where each building, court, the track, the trees, the lawns and
the pond are. Nothing here is drawn or walked yet (M1c-6b..e build it in
frontend3d; tools/campus_map.py draws it from above to check it).

The campus's own frame: metres, x east, y north, (0, 0) the south-west
corner inside the wall. The home building (the game's, floor_plan) stands
with its hallway's outer edge on HOME_SOUTH, its middle on HOME_MIDDLE_X;
``to_map`` turns a campus point into the ground floor's map px (x right, y
down: north is the map's top, where the classrooms' windows are).

The names are for the drawing from above only: the buildings carry no signs
(the user: nothing says what a building is for). Everything but the home
building is only seen: none is walked into.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from math import cos, hypot, pi, sin

from layout_prototypes import PX_PER_M

Rect = tuple[float, float, float, float]  # x0, y0, x1, y1 (m, campus frame)
Spot = tuple[float, float]

# Inside the wall.
CAMPUS: Rect = (0.0, 0.0, 355.0, 245.0)
WALL_HEIGHT = 1.9
FLOOR_HEIGHT = 3.6  # as the home building's (map_data FP_FLOOR_HEIGHT)
ROOF_PARAPET = 1.2

# The home building: its hallway's outer edge, the middle of its length.
HOME_SOUTH = 148.0
HOME_MIDDLE_X = 215.0


@dataclass(frozen=True)
class Building:
    """Seen from outside only. ``parts``: its footprint (an L is two);
    ``floors``: storeys of FLOOR_HEIGHT, or ``height`` (m) for a hall or a
    shed with no floors. ``kind``: courtyard (the four round the courtyard,
    one color: the user), block, hall (an arched roof), shed (a roof on
    posts), tower (the clock tower over the administration building's
    middle, its ground floor the passage)."""

    name: str
    parts: tuple[Rect, ...]
    kind: str = "block"
    floors: int = 0
    height: float = 0.0
    passage: Rect | None = None  # open through the ground floor (tower)

    @property
    def top(self) -> float:
        """Metres over the ground: its roof's (a block's: its parapet's)."""
        if self.floors:
            return self.floors * FLOOR_HEIGHT + ROOF_PARAPET
        return self.height


@dataclass(frozen=True)
class Court:
    """``rect``: the court with its run-off; ``play``: the lines' size
    (across, along), the long side north-south."""

    kind: str  # tennis, basketball, volleyball
    rect: Rect
    play: tuple[float, float]


@dataclass(frozen=True)
class Track:
    """A 300 m oval with RUNNING_LANES lanes, its south straight run on past
    both ends as the 100 m straight (SPRINT long with its start and run-out:
    the user, as long as the oval from end to end)."""

    middle_x: float
    south: float  # the outer edge of the south straight
    lap: float = 300.0
    inner_radius: float = 25.0
    lanes: int = 6
    lane_width: float = 1.22
    sprint: float = 135.0

    @property
    def width(self) -> float:
        return self.lanes * self.lane_width

    @property
    def outer_radius(self) -> float:
        return self.inner_radius + self.width

    @property
    def straight(self) -> float:
        """The straights' length: a lap measured 0.3 m out from the inner
        kerb."""
        return (self.lap - 2 * pi * (self.inner_radius + 0.3)) / 2

    @property
    def rect(self) -> Rect:
        half = self.straight / 2 + self.outer_radius
        return (self.middle_x - half, self.south, self.middle_x + half, self.south + 2 * self.outer_radius)

    @property
    def sprint_rect(self) -> Rect:
        return (self.middle_x - self.sprint / 2, self.south, self.middle_x + self.sprint / 2, self.south + self.width)

    @property
    def middle(self) -> Spot:
        return (self.middle_x, self.south + self.outer_radius)

    @property
    def field(self) -> Rect:
        """The football pitch inside it, 58 x 36 m."""
        x, y = self.middle
        return (x - 29, y - 18, x + 29, y + 18)


@dataclass(frozen=True)
class Gate:
    name: str
    x0: float
    x1: float
    y: float  # on the wall (0: the south wall, CAMPUS[3]: the north one)


# --- buildings ----------------------------------------------------------------

# The courtyard group: four aligned (x 115..225), the high school's as long
# as the administration building (the user); the clock tower's piece one
# floor higher, the passage through it from the gate to the courtyard.
COURTYARD_X = (115.0, 225.0)
WING = 12.0
COURTYARD: Rect = (COURTYARD_X[0] + WING, 55.0, COURTYARD_X[1] - WING, 95.0)

BUILDINGS: tuple[Building, ...] = (
    Building("行政大樓", ((115, 42, 225, 55),), "courtyard", floors=4),
    Building("鐘樓", ((163, 40.5, 177, 56.5),), "tower", floors=5, passage=(167, 40.5, 173, 56.5)),
    Building("教學大樓（西）", ((115, 55, 127, 95),), "courtyard", floors=4),
    Building("教學大樓（東）", ((213, 55, 225, 95),), "courtyard", floors=4),
    Building("高中部教學大樓", ((115, 95, 225, 108),), "courtyard", floors=4),
    # West: edges aligned (x 12..75).
    Building("活動中心", ((12, 48, 75, 80),), "hall", height=13.0),
    Building("科學大樓", ((12, 92, 75, 112),), floors=4),
    Building("藝能大樓", ((42, 128, 75, 160),), floors=3),
    Building("福利社", ((96, 132, 122, 152),), floors=1),
    Building("回收場", ((6, 214, 34, 236),), "shed", height=4.0),
    # East: east sides aligned (x 343); the library's west side on the
    # special classrooms' (x 282).
    Building("體育館", ((298, 188, 343, 236),), "hall", height=15.0),
    Building("社團大樓", ((293, 148, 343, 180),), floors=3),
    Building("圖書館", ((282, 90, 343, 137),), floors=3),
    Building("專科教室大樓", ((282, 8, 343, 28), (323, 28, 343, 70)), floors=4),
    # Along the south wall: two rows of bicycles and a way between them.
    Building("單車棚", ((96, 6, 156, 12),), "shed", height=2.6),
    Building("警衛室", ((184, 2, 193, 8),), floors=1),
)

# The gate wide enough for the whole school and a car or two (the user).
GATES: tuple[Gate, ...] = (
    Gate("校門", 160.0, 180.0, CAMPUS[1]),
    Gate("後門", 33.0, 45.0, CAMPUS[3]),
)

# --- sports -------------------------------------------------------------------

TRACK = Track(middle_x=HOME_MIDDLE_X, south=172.4)

# With their run-off, 4 m between two of a kind (the user: never touching).
COURT_GAP = 4.0
TENNIS = (18.3, 36.6)  # run-off; the lines 10.97 x 23.77
BASKETBALL = (19.0, 32.0)  # 15 x 28
VOLLEYBALL = (15.0, 24.0)  # 9 x 18


def _courts(kind: str, size: tuple[float, float], play, x0: float, y0: float, count: int) -> tuple[Court, ...]:
    w, h = size
    return tuple(
        Court(kind, (x0 + i * (w + COURT_GAP), y0, x0 + i * (w + COURT_GAP) + w, y0 + h), play)
        for i in range(count)
    )


COURTS: tuple[Court, ...] = (
    *_courts("tennis", TENNIS, (10.97, 23.77), 44.0, 199.0, 2),
    *_courts("basketball", BASKETBALL, (15.0, 28.0), 92.0, 203.0, 2),
    *_courts("volleyball", VOLLEYBALL, (9.0, 18.0), 44.0, 168.0, 3),
)

# Painted on the ground, no building: cars park here.
PARKING: Rect = (12, 8, 75, 38)

# --- green --------------------------------------------------------------------

# The user: mostly paved, as a real campus, the ways between the buildings
# included (not drawn as ways); grass only here.
LAWNS: tuple[tuple[str, Rect], ...] = (
    ("花園", (124, 27, 163, 39)),
    ("花園", (177, 27, 216, 39)),
    ("中庭", COURTYARD),
    ("綠帶", (128, 124, 168, 160)),
    ("生態區", (6, 126, 34, 208)),
    ("北牆樹列", (CAMPUS[0], 237.5, CAMPUS[2], CAMPUS[3])),
    ("東牆樹列", (347.5, CAMPUS[1], CAMPUS[2], 237.5)),
)

# The pond: an uneven round, lawn round it and a path round that.
POND_MIDDLE: Spot = (294.0, 60.0)
POND_RADII = (14.0, 10.0)
POND_PATH_OUT = 4.0  # from the water's edge to the path's middle
POND_PATH_WIDTH = 2.0
POND_LAWN: tuple[Spot, ...] = ((270, 33), (318, 31), (321, 60), (319, 87), (270, 87))
POND_POINTS = 40


def pond_outline() -> tuple[Spot, ...]:
    x, y = POND_MIDDLE
    rx, ry = POND_RADII
    out = []
    for k in range(POND_POINTS):
        a = 2 * pi * k / POND_POINTS
        r = 1 + 0.18 * sin(2 * a + 0.6) + 0.12 * sin(3 * a + 1.7)
        out.append((x + rx * r * cos(a), y + ry * r * sin(a)))
    return tuple(out)


def pond_path() -> tuple[Spot, ...]:
    """The middle of the path round the pond (POND_PATH_WIDTH wide): its
    edge pushed out POND_PATH_OUT, away from the middle."""
    x, y = POND_MIDDLE
    out = []
    for px, py in pond_outline():
        reach = hypot(px - x, py - y)
        share = (reach + POND_PATH_OUT) / reach
        out.append((x + (px - x) * share, y + (py - y) * share))
    return tuple(out)


TREE_PIT = 2.0  # a pit's side
ROW_EVERY = 9.0


def _row(fixed: float, start: float, stop: float, every: float, along_x: bool) -> tuple[Spot, ...]:
    out, at = [], start
    while at <= stop + 1e-9:
        out.append((at, fixed) if along_x else (fixed, at))
        at += every
    return tuple(out)


# Trees: in rows along the north and east walls (the east one as far south
# as the special classrooms' east side), in pits round the outside of the
# courtyard group (the user: not in front of the home building), in the
# ecology area, the gardens, the green belt and by the pond.
GATE_CLEAR = 3.0  # no tree this near a gate's ends (the user: never in its way)


def _clear_of_gates(spots: tuple[Spot, ...]) -> tuple[Spot, ...]:
    return tuple(
        (x, y) for x, y in spots
        if not any(g.x0 - GATE_CLEAR <= x <= g.x1 + GATE_CLEAR and abs(y - g.y) < 10 for g in GATES)
    )


TREE_ROWS: tuple[Spot, ...] = _clear_of_gates((
    *_row(240.5, 10.0, 350.0, ROW_EVERY, True),
    *_row(350.5, 8.0, 233.0, ROW_EVERY, False),
))
TREE_PITS: tuple[Spot, ...] = (
    *_row(112.0, 121.0, 220.0, 11.0, True),
    *_row(110.5, 60.0, 90.0, 10.0, False),
    *_row(229.5, 60.0, 90.0, 10.0, False),
)
TREES: tuple[Spot, ...] = (
    (12, 134), (26, 146), (14, 166), (28, 182), (12, 198), (24, 204),  # ecology area
    (166.5, 29), (173.5, 29), (166.5, 37), (173.5, 37),  # along the gate's way
    (132, 128), (163, 129), (133, 156), (163, 156),  # green belt
    (276, 82), (313, 82),  # by the pond
)


# --- the home building --------------------------------------------------------


@lru_cache(maxsize=1)
def _home_size() -> tuple[float, float, float]:
    """(length, depth to the hallway's outer edge, to the planter's), m,
    from the game's own ground floor."""
    from floor_plan import floor_plan, PLANTER, WALKWAY_WIDTH

    plan = floor_plan(1)
    _, _, width, depth = plan.map.walkable_bounds
    outside = WALKWAY_WIDTH + PLANTER
    return width / PX_PER_M, (depth - outside) / PX_PER_M, outside / PX_PER_M


def home_rect() -> Rect:
    length, depth, _ = _home_size()
    west = HOME_MIDDLE_X - length / 2
    return (west, HOME_SOUTH, west + length, HOME_SOUTH + depth)


def home_front() -> Rect:
    """The walkway and the planter past the ground floor's hallway."""
    x0, y0, x1, _ = home_rect()
    return (x0, y0 - _home_size()[2], x1, y0)


def to_map(x: float, y: float) -> tuple[float, float]:
    """A campus point in the ground floor's map px."""
    west, _, _, north = home_rect()
    return ((x - west) * PX_PER_M, (north - y) * PX_PER_M)


def from_map(x: float, y: float) -> Spot:
    west, _, _, north = home_rect()
    return (west + x / PX_PER_M, north - y / PX_PER_M)


# --- checks -------------------------------------------------------------------


def footprints() -> list[tuple[str, Rect]]:
    """What stands or is laid on the ground, each once: the buildings (the
    clock tower's piece is part of the administration building), the
    courts, the track with its straight, the parking, the home building
    with its front."""
    out = [(b.name, part) for b in BUILDINGS if b.kind != "tower" for part in b.parts]
    out += [(f"{c.kind}{i}", c.rect) for i, c in enumerate(COURTS)]
    out += [("跑道", TRACK.rect), ("直線跑道", TRACK.sprint_rect), ("停車場", PARKING)]
    out += [("本棟", home_rect()), ("本棟前", home_front())]
    return out


def overlap(a: Rect, b: Rect) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
