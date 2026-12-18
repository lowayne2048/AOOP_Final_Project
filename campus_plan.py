"""M1c-6a: the campus round the home building, as the user laid it out
(2026-12-18, NOTES.md; the drawing C:\\AOOP3D\\shots\\M1c6_campus_final.png).

Only data: where each building, court, the track, the trees, the lawns and
the pond are (M1c-6b..e build them in frontend3d; tools/campus_map.py draws
it from above to check it; M1c-7b: campus_ground walks it).

The campus's own frame: metres, x east, y north, (0, 0) the south-west
corner inside the wall. The home building (the game's, floor_plan) stands
with its hallway's outer edge on HOME_SOUTH, its middle on HOME_MIDDLE_X;
``to_map`` turns a campus point into the ground floor's map px (x right, y
down: north is the map's top, where the classrooms' windows are).

The names are for the drawing from above only: the buildings carry no signs
(the user: nothing says what a building is for). None but the home building
is walked into; M1c-7a: what blocks the player out there (``obstacles``,
``walk_area``; campus_ground puts them on the ground floor's map).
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


# Brick planters as the home building's (the user: some by the buildings,
# or it is too bare), 1.5 m off a side with windows: the rect, and which
# way the building is (its low bushes along that side of the bed).
PLANTER_DEEP = 1.5
PLANTERS: tuple[tuple[Rect, str], ...] = (
    ((33.5, 89.0, 53.5, 90.5), "north"),  # 科學大樓, south of it
    ((48.5, 125.0, 68.5, 126.5), "north"),  # 藝能大樓
    ((76.5, 55.0, 78.0, 73.0), "west"),  # 活動中心, east of it
    ((279.0, 104.0, 280.5, 124.0), "east"),  # 圖書館, west of it
    ((308.0, 145.0, 328.0, 146.5), "north"),  # 社團大樓
    ((279.0, 11.0, 280.5, 25.0), "east"),  # 專科教室大樓
    ((295.0, 202.0, 296.5, 222.0), "east"),  # 體育館
)
PLANTER_BUSH_EVERY = 4.0


def planter_bushes(rect: Rect, side: str) -> list[Spot]:
    """Low bushes along a planter's side by the building, every
    PLANTER_BUSH_EVERY m."""
    x0, y0, x1, y1 = rect
    along_x = side in ("north", "south")
    length = (x1 - x0) if along_x else (y1 - y0)
    count = max(1, round(length / PLANTER_BUSH_EVERY))
    inset = 0.55  # (a bush about 0.45 round: inside the bed)
    out = []
    for i in range(count):
        at = (i + 0.5) / count
        if along_x:
            out.append((x0 + (x1 - x0) * at, y1 - inset if side == "north" else y0 + inset))
        else:
            out.append((x1 - inset if side == "east" else x0 + inset, y0 + (y1 - y0) * at))
    return out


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


# --- what stands in the way (M1c-7a) -------------------------------------------
# Where the small things stand, here (not in frontend3d) so that what is
# drawn and what blocks the player are the same places.

SHRUBS_IN_WOODS = 26
BENCH = (1.8, 0.45, 0.45)  # long, deep, high
SHED_POST, SHED_POSTS_EVERY = 0.16, 4.0
NET_POST = 0.1
NET_OUT = {"tennis": 0.9, "volleyball": 1.0}  # the posts past the sidelines
HOOP_BEHIND = 1.2  # a basketball pole behind the end line
HOOP_POLE = 0.2
GOAL = (5.0, 2.0, 0.12)  # wide, high, the posts' thickness
GOAL_DEEP = 1.5  # its frame back on the ground
FENCE_GATE = 2.0  # the way into a tennis court: in the middle of its south side
FENCE = 0.1  # a fence's thickness, as it blocks
TRUNK = 0.4  # a tree's trunk, as it blocks (a square)
SHRUB_BLOCK = 1.6  # a shrub blocks this times its size, a square
WALK_INSET = 0.25  # the wall's pillars stand this far in
GATE_PILLAR = 1.0  # a gate's pillars: square, on the wall's line


def _lawn(name: str) -> Rect:
    return next(rect for kind, rect in LAWNS if kind == name)


@lru_cache(maxsize=1)
def woods_shrubs() -> tuple[tuple[float, float, float, int], ...]:
    """The ecology area's shrubs between its trees: (x, y, size, which of
    two greens)."""
    from random import Random

    x0, y0, x1, y1 = _lawn("生態區")
    random = Random("campus woods")
    trees = [t for t in TREES if x0 <= t[0] <= x1 and y0 <= t[1] <= y1]
    out = []
    while len(out) < SHRUBS_IN_WOODS:
        x, y = random.uniform(x0 + 1.5, x1 - 1.5), random.uniform(y0 + 1.5, y1 - 1.5)
        if any((x - tx) ** 2 + (y - ty) ** 2 < 4.0 for tx, ty in trees):
            continue
        out.append((x, y, random.uniform(0.7, 1.3), random.choice((0, 1))))
    return tuple(out)


@lru_cache(maxsize=1)
def belt_shrubs() -> tuple[tuple[float, float, float], ...]:
    """The green belt's shrubs, three at each corner and in its middle:
    (x, y, size)."""
    from random import Random

    x0, y0, x1, y1 = _lawn("綠帶")
    random = Random("campus green belt")
    out = []
    for x, y in ((x0 + 3, y0 + 8), (x1 - 3, y0 + 8), (x0 + 3, y1 - 8), (x1 - 3, y1 - 8), ((x0 + x1) / 2, (y0 + y1) / 2)):
        for _ in range(3):
            out.append((x + random.uniform(-1.5, 1.5), y + random.uniform(-1.5, 1.5), random.uniform(0.6, 1.0)))
    return tuple(out)


def benches() -> tuple[tuple[float, float, int], ...]:
    """The green belt's benches along its long sides, facing in: (x, y,
    which way they face: 1 north)."""
    x0, y0, x1, y1 = _lawn("綠帶")
    return tuple((x0 + (x1 - x0) * share, y, way) for y, way in ((y0 + 3, 1), (y1 - 3, -1)) for share in (0.3, 0.5, 0.7))


def shed_posts(building: Building) -> list[Spot]:
    """Posts along a shed's long sides; nothing else stands under it."""
    x0, y0, x1, y1 = building.parts[0]
    p = SHED_POST / 2
    if x1 - x0 >= y1 - y0:
        count = max(1, round((x1 - x0) / SHED_POSTS_EVERY))
        return [(x0 + (x1 - x0) * i / count, y) for i in range(count + 1) for y in (y0 + p, y1 - p)]
    count = max(1, round((y1 - y0) / SHED_POSTS_EVERY))
    return [(x, y0 + (y1 - y0) * i / count) for i in range(count + 1) for x in (x0 + p, x1 - p)]


def play_rect(court: Court) -> Rect:
    """Inside a court's lines (its rect has the run-off round them)."""
    x0, y0, x1, y1 = court.rect
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    w, h = court.play
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def net_line(court: Court) -> tuple[float, float, float]:
    """A tennis or volleyball court's net: from post to post (x0, x1), at y."""
    px0, py0, px1, py1 = play_rect(court)
    out = NET_OUT[court.kind]
    return (px0 - out, px1 + out, (py0 + py1) / 2)


def hoop_poles(court: Court) -> list[tuple[float, float, float, int]]:
    """A basketball court's two poles behind its end lines: (x, y, the end
    line's y, which way the court lies from it: 1 north)."""
    px0, py0, px1, py1 = play_rect(court)
    cx = (px0 + px1) / 2
    return [(cx, end - way * HOOP_BEHIND, end, way) for end, way in ((py0, 1), (py1, -1))]


def goals() -> list[tuple[float, float, int]]:
    """The football pitch's goals on its goal lines: (x, y, which way open:
    1 east)."""
    x0, y0, x1, y1 = TRACK.field
    my = (y0 + y1) / 2
    return [(x0, my, 1), (x1, my, -1)]


def fence_runs(court: Court) -> list[tuple[Spot, Spot]]:
    """A tennis court's fence round its run-off, open FENCE_GATE in the
    middle of its south side."""
    x0, y0, x1, y1 = court.rect
    middle = (x0 + x1) / 2
    return [
        ((x0, y0), (middle - FENCE_GATE / 2, y0)),
        ((middle + FENCE_GATE / 2, y0), (x1, y0)),
        ((x1, y0), (x1, y1)),
        ((x1, y1), (x0, y1)),
        ((x0, y1), (x0, y0)),
    ]


@dataclass(frozen=True)
class Obstacle:
    """Something the player cannot walk through (campus metres). ``wall``:
    walking into it costs urgency (M1c-7b): a building's or the campus
    wall's face, a tree's trunk (M5-3a, the user)."""

    kind: str
    rect: Rect
    wall: bool = False


def _minus(rect: Rect, hole: Rect) -> list[Rect]:
    """``rect`` but ``hole``, in up to four rects."""
    if not overlap(rect, hole):
        return [rect]
    x0, y0, x1, y1 = rect
    hx0, hy0, hx1, hy1 = max(x0, hole[0]), max(y0, hole[1]), min(x1, hole[2]), min(y1, hole[3])
    out = [(x0, y0, x1, hy0), (x0, hy1, x1, y1), (x0, hy0, hx0, hy1), (hx1, hy0, x1, hy1)]
    return [r for r in out if r[2] - r[0] > 1e-9 and r[3] - r[1] > 1e-9]


def _square(x: float, y: float, side: float) -> Rect:
    return (x - side / 2, y - side / 2, x + side / 2, y + side / 2)


def _bar(a: Spot, b: Spot, thick: float) -> Rect:
    (ax, ay), (bx, by) = a, b
    return (min(ax, bx) - thick / 2, min(ay, by) - thick / 2, max(ax, bx) + thick / 2, max(ay, by) + thick / 2)


def _water(rows: float = 0.5) -> list[Rect]:
    """The pond's water as strips ``rows`` m deep, each as wide as the
    water is anywhere within it (so no water is left out)."""
    outline = pond_outline()
    edges = list(zip(outline, outline[1:] + outline[:1]))
    low, high = min(y for _, y in outline), max(y for _, y in outline)
    out, y = [], low
    while y < high:
        top = min(y + rows, high)
        xs = []
        for (ax, ay), (bx, by) in edges:
            for t in (0.0, 1.0):  # each edge's ends within the strip
                px, py = (ax, ay) if t == 0 else (bx, by)
                if y <= py <= top:
                    xs.append(px)
            for line in (y, top):  # where it crosses the strip's sides
                if min(ay, by) < line < max(ay, by):
                    xs.append(ax + (bx - ax) * (line - ay) / (by - ay))
        if xs:
            out.append((min(xs), y, max(xs), top))
        y = top
    return out


@lru_cache(maxsize=1)
def obstacles() -> tuple[Obstacle, ...]:
    """Everything outside the home building that blocks the player; the
    wall all round is the edge of where one can walk (``walk_area``)."""
    passages = [b.passage for b in BUILDINGS if b.passage]
    out: list[Obstacle] = []
    for building in BUILDINGS:
        if building.kind == "shed":
            out += [Obstacle("post", _square(x, y, SHED_POST)) for x, y in shed_posts(building)]
            continue
        for part in building.parts:
            pieces = [part]
            for hole in passages:
                pieces = [piece for p in pieces for piece in _minus(p, hole)]
            out += [Obstacle("building", piece, wall=True) for piece in pieces]
    for gate in GATES:
        for x in (gate.x0 - GATE_PILLAR / 2, gate.x1 + GATE_PILLAR / 2):
            out.append(Obstacle("gate_pillar", _square(x, gate.y, GATE_PILLAR), wall=True))
    out += [Obstacle("pit", _square(x, y, TREE_PIT)) for x, y in TREE_PITS]
    out += [Obstacle("tree", _square(x, y, TRUNK), wall=True) for x, y in (*TREE_ROWS, *TREES)]
    out += [Obstacle("shrub", _square(x, y, SHRUB_BLOCK * size)) for x, y, size, _ in woods_shrubs()]
    out += [Obstacle("shrub", _square(x, y, SHRUB_BLOCK * size)) for x, y, size in belt_shrubs()]
    out += [Obstacle("garden", rect) for kind, rect in LAWNS if kind == "花園"]
    out += [Obstacle("planter", rect) for rect, _ in PLANTERS]
    long, deep, _ = BENCH
    out += [Obstacle("bench", (x - long / 2, y - deep / 2, x + long / 2, y + deep / 2)) for x, y, _ in benches()]
    out += [Obstacle("water", rect) for rect in _water()]
    for court in COURTS:
        if court.kind in NET_OUT:
            x0, x1, y = net_line(court)
            out.append(Obstacle("net", _bar((x0, y), (x1, y), NET_POST)))
        if court.kind == "tennis":
            out += [Obstacle("fence", _bar(a, b, FENCE)) for a, b in fence_runs(court)]
        if court.kind == "basketball":
            out += [Obstacle("pole", _square(x, y, HOOP_POLE)) for x, y, _, _ in hoop_poles(court)]
    wide, _, post = GOAL
    for x, y, way in goals():
        for side in (-1, 1):
            py = y + side * wide / 2
            out.append(Obstacle("goal", _square(x, py, post)))
            out.append(Obstacle("goal", _bar((x, py), (x - way * GOAL_DEEP, py), post / 2)))
    return tuple(out)


def walk_area() -> Rect:
    """Where one can walk: inside the wall, clear of its pillars."""
    x0, y0, x1, y1 = CAMPUS
    return (x0 + WALK_INSET, y0 + WALK_INSET, x1 - WALK_INSET, y1 - WALK_INSET)


def to_map_rect(rect: Rect) -> tuple[int, int, int, int]:
    """A campus rect in the ground floor's map px (x, y, width, height),
    rounded outwards (it blocks at least all of it)."""
    from math import ceil, floor

    (left, top), (right, bottom) = to_map(rect[0], rect[3]), to_map(rect[2], rect[1])
    x, y = floor(left), floor(top)
    return (x, y, ceil(right) - x, ceil(bottom) - y)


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


# --- M5-3c: where the home building's pupils go at a break ---------------------
#
# The user: only to the track, the courts and the tuck shop, by a few fixed
# routes (no network of ways), out at either end of the ground floor's
# walkway. A route is campus points from a ``DOOR`` (still on the ground
# floor's map: there an NPC is in the building or out) to where it goes;
# the way back is the same backwards.

OUT_WEST, OUT_EAST, OUT_SOUTH = "west", "east", "south"
# Ground floor's map px: on the walkway at its ends, and (south) in the gap
# between its two planters (one way out for everyone would be one queue).
DOORS = {OUT_WEST: (16, 700), OUT_EAST: (4230, 700), OUT_SOUTH: (2123, 830)}
# Out past the walkway's end, and up or down beside the building (m).
_BESIDE = {OUT_WEST: 170.6, OUT_EAST: 259.4}
_NORTH_OF_HOME = 166.0  # between the home building and the track
_EAST_OF_COURTS = 141.0  # between the basketball courts and the track's curve
_SOUTH_OF_BELT = 121.0  # between the high school's building and the green belt


@dataclass(frozen=True)
class Outing:
    """Somewhere to go: ``area`` is where those there walk about (campus m,
    a rect), ``shop`` that it is a building one goes into (``area`` its
    door's spot), ``doors`` the ways out of the building it is gone to by
    (each goes by the nearest of them)."""

    name: str
    area: Rect
    doors: tuple[str, ...]
    shop: bool = False


OUTINGS = (
    Outing("操場", (190.0, 190.0, 240.0, 219.0), (OUT_WEST, OUT_EAST)),
    # (M5-3f, the user: from the east end too, round the building's north.)
    Outing("籃球場", (94.0, 205.0, 132.0, 233.0), (OUT_WEST, OUT_EAST)),
    Outing("排球場", (46.0, 170.0, 95.0, 190.0), (OUT_WEST, OUT_EAST)),
    Outing("福利社", (108.0, 130.6, 110.0, 130.6), (OUT_WEST, OUT_SOUTH), shop=True),
)
# How many of those who go out go to each (the user's three: the track,
# the courts, the tuck shop).
OUTING_SHARES = {"操場": 0.4, "籃球場": 0.15, "排球場": 0.15, "福利社": 0.3}


def door_spot(door: str) -> Spot:
    """Where the walkway's ``door`` end is, campus m."""
    return from_map(*DOORS[door])


def outing_route(door: str, outing: Outing) -> list[Spot]:
    """From the walkway's ``door`` end to ``outing``'s area (its middle's
    nearest edge for the fields; the door for the shop), campus m."""
    x0, y0, x1, y1 = outing.area
    if door == OUT_SOUTH:  # (only to the tuck shop: straight down past the planters)
        x, _ = door_spot(door)
        return [door_spot(door), (x, _SOUTH_OF_BELT), (x1 + 14.0, _SOUTH_OF_BELT), (x0 + (x1 - x0) / 2, y0)]
    beside = _BESIDE[door]
    start = [door_spot(door), (beside, door_spot(door)[1])]
    if outing.name == "操場":
        middle = (x0 + x1) / 2 + (-12.0 if door == OUT_WEST else 12.0)
        return [*start, (beside, _NORTH_OF_HOME), (middle, y0)]
    if outing.name == "籃球場":
        return [*start, (beside, _NORTH_OF_HOME), (_EAST_OF_COURTS, _NORTH_OF_HOME),
                (_EAST_OF_COURTS, (y0 + y1) / 2), (x1, (y0 + y1) / 2)]
    if outing.name == "排球場":
        return [*start, (beside, _NORTH_OF_HOME), (x1 + 3.0, _NORTH_OF_HOME), (x1 + 3.0, y1 - 4.0), (x1, y1 - 4.0)]
    if outing.shop:
        return [*start, (beside, _SOUTH_OF_BELT), (x1 + 14.0, _SOUTH_OF_BELT), (x0 + (x1 - x0) / 2, y0)]
    raise ValueError(outing.name)


# M5-3e (the user): open ground where the other buildings' pupils walk about
# at a break (campus m; the fields and the courts too), and how many of them
# each draws.
OPEN_AREAS: tuple[tuple[str, Rect, float], ...] = (
    ("本棟南側", (176.0, 118.0, 254.0, 140.0), 2.0),
    ("福利社西側", (78.0, 128.0, 95.0, 158.0), 0.5),
    ("高中部西側", (80.0, 15.0, 106.0, 105.0), 2.0),
    ("高中部東側", (234.0, 8.0, 268.0, 35.0), 1.0),
    ("操場", (190.0, 190.0, 240.0, 219.0), 2.0),
    ("籃球場", (94.0, 205.0, 132.0, 233.0), 1.0),
    ("排球場", (46.0, 170.0, 95.0, 190.0), 0.5),
)


# --- checks -------------------------------------------------------------------


def footprints() -> list[tuple[str, Rect]]:
    """What stands or is laid on the ground, each once: the buildings (the
    clock tower's piece is part of the administration building), the
    courts, the track with its straight, the parking, the home building
    with its front."""
    out = [(b.name, part) for b in BUILDINGS if b.kind != "tower" for part in b.parts]
    out += [(f"{c.kind}{i}", c.rect) for i, c in enumerate(COURTS)]
    out += [("跑道", TRACK.rect), ("直線跑道", TRACK.sprint_rect), ("停車場", PARKING)]
    out += [(f"花圃{i}", rect) for i, (rect, _) in enumerate(PLANTERS)]
    out += [("本棟", home_rect()), ("本棟前", home_front())]
    return out


def overlap(a: Rect, b: Rect) -> bool:
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
