"""A2b: what the player is told while playing in 3D, in Chinese: how urgent
it is, the floor, the place in line, what is said and the keys, and a small
map (M turns it off and on).

``hud_of`` reads the game. Its English (the top-down game keeps it) is put
into Chinese here (``MESSAGES``, ``KEYS``); what NPCs and doors say is
Chinese already. The map has no people on it and the stall doors always
shut: who is in which stall, and how long the lines are, is for the player
to go and see. With the developer tools (debug3d, A2c) it is larger and
they draw the NPCs on it.
"""

from __future__ import annotations

from dataclasses import dataclass
from math import hypot

from frontend3d.screen2d import EDGE_PX, Layer
from map_data import RESTROOM_VIEW_SIZE, SCREEN_SIZE

MESSAGES = {
    "No response.": "沒有回應。",
    "Unlocked.": "解鎖了。",
    "Locked.": "上鎖了。",
    "Close the door first.": "要先把門關上。",
    "Unlock the door first (L).": "要先解鎖（L）。",
    "Lock the door first (L).": "要先上鎖（L）。",
    "It's locked.": "門鎖著。",
    "Out of order.": "故障，暫停使用。",
    "This stall can't be used now.": "這間現在不能用。",
    "Someone is already in here!": "裡面已經有人了！",
    "The toilet is clogged.": "馬桶塞住了。",
}
KEYS = {
    "E: Sit Down": "E：坐上馬桶",  # G4-5a
    "E / Click: Push": "連按 E 或滑鼠左鍵：用力",
    "WASD: Stand Up": "WASD：站起來",
    "K: Knock": "K：敲門",
    "L: Lock": "L：上鎖",
    "L: Unlock": "L：解鎖",
    "F: Open Door": "F：開門",
}
NO_VIEW = "這裡還沒有 3D 畫面（完整的校園請用 --map）"
WARNING_AT = 80  # % (hud.UrgencyHUD)

DARK = (20, 24, 30, 190)
WHITE, PALE = (255, 255, 255), (220, 226, 234)
# G4-1: the urgency is a gut slime fills (colon3d), its box's top left
# here; the warning beside it (G4-2: no per cent: the gut is not the true
# urgency, which the developer tools show).
GUT_AT, GUT_SCALE = (40, 10), 1.2  # G4-1.1: as large as drawn this many times
WARNING_PLACE = (GUT_AT[0] + round(130 * GUT_SCALE), GUT_AT[1] + round(60 * GUT_SCALE))

# The small map: as large as the Pygame view's and as much of the place.
MAP = (SCREEN_SIZE[0] - 248, SCREEN_SIZE[1] - 188, 240, 180)
MAP_SCALE = MAP[2] / RESTROOM_VIEW_SIZE[0]
# A2c: with the developer tools, a whole restroom.
LARGE_MAP, LARGE_MAP_SCALE = (SCREEN_SIZE[0] - 400, SCREEN_SIZE[1] - 508, 392, 500), 1.0
OUTSIDE, FLOOR, WALL = (30, 34, 41), (206, 212, 218), (62, 68, 79)
PARTITION, FIXTURE, DOOR = (118, 126, 138), (164, 172, 182), (150, 98, 58)
STEPS = ((150, 160, 172), (176, 185, 196))
PLAYER = (230, 60, 60)
# M1c-7c: on the ground floor the campus round the building too (from
# campus_plan), and out of the building the map zoomed out to about
# CAMPUS_VIEW_M across. No names on it (the user: none on the buildings).
CAMPUS_VIEW_M = 80
CAMPUS_SCALE = MAP[2] / (CAMPUS_VIEW_M * 50)
PAVED, LAWN, TRACK, COURT = (150, 154, 160), (112, 150, 96), (170, 98, 82), (96, 128, 160)
WATER, BUILDING, TREE = (84, 132, 184), (88, 94, 106), (70, 112, 70)
STRIP_M = 1.0  # round things (the track, the pond) in strips this deep
# M5-3b: the bell for class: the screen darkens this fast, says it is class
# time, and lightens again as fast on the next break.
FADE_S = 0.8
SHADE_STEPS = 16  # (drawn again only this often in a fade)
IN_CLASS_TEXT = "上課中……"
CHEER_TEXT = "成功！"  # G5-3: cheered, before the results (scenes.CHEER_S)
# G4-8 (the user): an achievement reached: its name (never how much it
# eased), this long, at the top in the middle.
ACHIEVED_SHOW_S = 3.0
ACHIEVED_PLACE = (640, 104)
ACHIEVED_COLOR = (255, 214, 110)


def gut_moves(manager) -> tuple[tuple, bool]:
    """G4-6, G4-7: what moves the gut, from the felt urgency: its waves
    (felt_urgency.Wave) and whether in an omen (trembling)."""
    felt = manager.felt
    if felt is None:
        return (), False
    return tuple(felt.waves), felt.omen


@dataclass(frozen=True)
class Hud:
    fill: float  # G4-6: the felt urgency (0-1, over 1 out of the anus; in colon3d.FILL_STEPS; colon3d puts it along the gut)
    percent: int  # (G4-2: not shown: the developer tools show it, from the game)
    alarm: bool
    floor: str
    lines: tuple[tuple[str, str], ...]  # (what it is, text), the lowest last
    clock: str = ""  # M5-3b: which break (G4-4: not how long it has left)
    shade: int = 0  # M5-3b: how dark the screen is, of SHADE_STEPS
    in_class: bool = False
    achieved: str = ""  # G4-8: the achievement(s) just reached ("": none)
    held_back: bool = False  # G4-11: the slime just back in ("憋回去了！")
    passing: float | None = None  # G4-11: sitting, the share pushed out (colon3d.pose)
    cheering: bool = False  # G5-3: a success cheered, before the results


def chinese(hint: str) -> str:
    """The keys, each put into Chinese."""
    return "　　".join(KEYS.get(part.strip(), part.strip()) for part in hint.split("|"))


def floor_name(floor: int) -> str:
    from floor_plan import ROOF

    return "頂樓" if floor == ROOF else f"{floor} 樓"


def break_name(number: int) -> str:
    """G4-4 (the user): which break, not how long it has left: class is
    near only as the crowds go back to their classrooms."""
    return f"第 {number} 節下課"


def break_clock(number: int, left_s: float) -> str:
    """M5-3b: ``第 2 節下課　2:35`` (seconds rounded up); G4-4: in the
    developer tools only (debug3d)."""
    from math import ceil

    seconds = ceil(max(0.0, left_s) - 1e-9)
    return f"第 {number} 節下課　{seconds // 60}:{seconds % 60:02d}"


def shade_of(manager) -> int:
    """M5-3b: how dark the screen is: going dark at the bell for class,
    light again as the next break starts."""
    from scenes import CLASS_TIME_S, GameState

    if manager.state is GameState.IN_CLASS:
        level = min(1.0, (CLASS_TIME_S - manager.class_left_s) / FADE_S)
    elif manager.break_number > 1:
        level = max(0.0, 1.0 - manager.break_s / FADE_S)
    else:
        level = 0.0
    return round(level * SHADE_STEPS)


def hud_of(manager) -> Hud | None:
    """What there is to tell (None: no one is being played)."""
    from floor_scene import PlayScene
    from scenes import StartScene

    scene, urgency = manager.current_scene, manager.urgency
    if urgency is None or isinstance(scene, StartScene):
        return None
    lines = []
    if isinstance(scene, PlayScene):
        place = scene.queue_place()
        if place is not None:
            lines.append(("line", f"排隊第 {place} 位"))
        if scene.interaction_message is not None:
            lines.append(("said", MESSAGES.get(scene.interaction_message, scene.interaction_message)))
        hint = scene.key_hint()
        if hint is not None:
            lines.append(("keys", chinese(hint)))
    else:
        lines.append(("said", NO_VIEW))
    # G4-1 (the user): the lasting urgency and a while's are one slime;
    # G4-6 (the user): what is shown is the felt urgency, the warning too
    # (nothing on the screen is to be trusted)
    from frontend3d.colon3d import FILL_STEPS, LOWEST_FILL, MOST_FILL
    from scenes import GameState

    felt = urgency.total_urgency if manager.felt is None else manager.felt.value
    fill = round(FILL_STEPS * max(LOWEST_FILL, min(felt / 100, MOST_FILL))) / FILL_STEPS
    # G4-11 (the user): sitting, it slides on out of the anus as pushed
    sitting = manager.defecation
    passing = None if sitting is None else min(1.0, sitting.pushes / sitting.needed)
    # G4-11 (the user): only as it shoots up, not all the while high
    felt_now = manager.felt
    alarm = felt >= WARNING_AT if felt_now is None else felt_now.alarm_s > 0
    return Hud(
        fill, round(felt), alarm,
        floor_name(manager.floor), tuple(lines),
        break_name(manager.break_number), shade_of(manager),
        manager.state is GameState.IN_CLASS,
        achieved_now(manager),
        held_back=felt_now is not None and felt_now.held_back_s > 0,
        passing=passing,
        cheering=manager.cheering,
    )


def achieved_now(manager) -> str:
    """G4-8: ``成就達成：頂樓的風`` for ACHIEVED_SHOW_S after it is reached
    ("": none just now)."""
    names = [
        earned.name for earned in manager.rewards.achievements.earned
        if earned.break_number == manager.break_number and 0 <= manager.break_s - earned.second < ACHIEVED_SHOW_S
    ]
    return f"成就達成：{'、'.join(names)}" if names else ""


class Pace:
    """G4-3: whether the player is running, from how far they went in the
    break's time since the last look (the game keeps no such thing: the
    view only reads it). Up or down the stairs, a new break: not."""

    def __init__(self) -> None:
        self._last: tuple | None = None

    def running(self, manager) -> bool:
        player, urgency = manager.player, manager.urgency
        if player is None or urgency is None:
            self._last = None
            return False
        middle = (player.position.x + player.width / 2, player.position.y + player.height / 2)
        now = (manager.floor, manager.break_number, manager.break_s, middle)
        last, self._last = self._last, now
        if last is None or last[:2] != now[:2] or now[2] <= last[2]:
            return False
        speed = hypot(middle[0] - last[3][0], middle[1] - last[3][1]) / (now[2] - last[2])
        return speed > (urgency.settings.walking_speed + urgency.settings.running_speed) / 2


class HudView(Layer):
    """Draws a Hud over the 3D view; built again only when it changes."""

    # Middle y and size of each kind of line.
    LINES = {"line": (590, 24), "said": (636, 30), "keys": (690, 24)}

    def __init__(self, render2d, font=None) -> None:
        super().__init__(render2d, "hud", 40, font)
        self._shown: tuple | None = None
        # G4-1: the gut is made once, first (under all the rest); G4-3: it
        # moves each moment (tick)
        from frontend3d.colon3d import ColonView

        self.colon = ColonView(self, GUT_AT, GUT_SCALE)
        self.gut = self.colon.box
        self.gut.hide()

    def tick(self, dt: float, running: bool, waves=(), omen: bool = False) -> None:
        """G4-3: the gut squeezing, its anus, shaking as the player runs;
        G4-6: each of the felt urgency's ``waves`` (felt_urgency.Wave) it has
        not started yet; G4-7: trembling in its ``omen``."""
        self.colon.squeeze(waves)
        if not self.gut.isHidden():
            self.colon.tick(dt, running, omen)

    def show(self, hud: Hud | None, size: tuple[int, int]) -> None:
        if (hud, size) == self._shown:
            return
        self._shown = (hud, size)
        for child in self.root.getChildren():
            if child != self.gut:
                child.detachNode()
        if hud is None or min(size) <= 0:
            self.gut.hide()
            return
        self.fit(size)
        self.gut.show()
        self.colon.show(hud.fill, hud.passing)
        if hud.held_back:  # G4-11
            self.text("憋回去了！", *WARNING_PLACE, 26, (140, 230, 160), "left", DARK)
        elif hud.alarm:
            self.text("快忍不住了！", *WARNING_PLACE, 26, (255, 120, 110), "left", DARK)
        top = 36  # (the floor and the clock, at the right)
        self.text(hud.floor, SCREEN_SIZE[0] - 40, top, 24, WHITE, "right", DARK)
        if hud.clock:
            self.text(hud.clock, SCREEN_SIZE[0] - 40, top + 40, 22, PALE, "right", DARK)
        for kind, text in hud.lines:
            middle, high = self.LINES[kind]
            self.text(text, SCREEN_SIZE[0] / 2, middle, high, WHITE if kind == "said" else PALE, behind=DARK)
        if hud.shade:
            # (well past the game's screen: the window's bars too)
            reach = 4 * max(SCREEN_SIZE)
            self.card((-reach, -reach, 3 * reach, 3 * reach), (0, 0, 0, round(255 * hud.shade / SHADE_STEPS)))
        if hud.achieved:  # G4-8
            self.text(hud.achieved, *ACHIEVED_PLACE, 30, ACHIEVED_COLOR, behind=DARK)
        if hud.in_class:
            self.text(IN_CLASS_TEXT, SCREEN_SIZE[0] / 2, SCREEN_SIZE[1] / 2, 44, WHITE)
        if hud.cheering:  # G5-3
            self.text(CHEER_TEXT, SCREEN_SIZE[0] / 2, SCREEN_SIZE[1] / 2, 56, ACHIEVED_COLOR, behind=DARK)


class MapView(Layer):
    """The place round the player from above, north up."""

    def __init__(self, render2d, font=None) -> None:
        super().__init__(render2d, "map", 41, font)
        self.on = True
        self.box, self.scale = MAP, MAP_SCALE
        self._back = None
        self._place = self.root.attachNewNode("place", 1)  # moved under the player
        self._drawn: dict[int, object] = {}  # a place's picture, by its map
        self._campus = None  # M1c-7c: the campus's, under the ground floor's
        self._size: tuple[int, int] | None = None
        self.arrow = None

    def toggle(self) -> None:
        self.on = not self.on

    def enlarge(self, large: bool) -> None:
        box = LARGE_MAP if large else MAP
        if box != self.box:
            self.box, self.scale = box, LARGE_MAP_SCALE if large else MAP_SCALE
            if self.arrow is not None:
                self._frame()

    def layer(self, name: str):
        """A node to draw on, over the place, in the place's own px."""
        return self._place.attachNewNode(name, 1)

    def show(self, manager, size: tuple[int, int]) -> None:
        from floor_scene import PlayScene

        scene, player = manager.current_scene, manager.player
        if not self.on or player is None or not isinstance(scene, PlayScene) or min(size) <= 0 or shade_of(manager):
            self.root.hide()  # (M5-3b: not over the dark screen)
            return
        self.root.show()
        if self.arrow is None:
            self._frame()
        if size != self._size:
            self._size = size
            self.fit(size)
        data = scene.game_map.data
        if id(data) not in self._drawn:
            self._drawn[id(data)] = self._draw(data)
        for key, node in self._drawn.items():
            node.show() if key == id(data) else node.hide()
        # M1c-7c: the campus on the ground floor; zoomed out out there.
        grounds = getattr(scene.game_map, "grounds", None)
        if grounds is not None and self._campus is None:
            self._campus = self._draw_campus()
        if self._campus is not None:
            self._campus.show() if grounds is not None else self._campus.hide()
        out = grounds is not None and not scene.game_map.walkable_bounds.contains(player.rect)
        scale = CAMPUS_SCALE if out else self.scale
        self._place.setScale(scale)
        x, y = player.rect.center
        left, top, width, height = self.box
        middle = (None if out else self._middle(data)) or (x, y)
        left, top = left + width / 2 - middle[0] * scale, top + height / 2 - middle[1] * scale
        self._place.setPos(left, 0, -top)
        self.arrow.setPos(left + x * scale, 0, -(top + y * scale))
        self.arrow.setR(player.yaw_deg + 90)

    def _frame(self) -> None:
        from panda3d.core import Point3

        for node in (self._back, self.arrow):
            if node is not None:
                node.removeNode()
        x, y, width, height = self.box
        back = self._back = self.root.attachNewNode("back", 0)
        self.card((x - EDGE_PX, y - EDGE_PX, width + 2 * EDGE_PX, height + 2 * EDGE_PX), PALE, back)
        self.card(self.box, OUTSIDE, back)
        self._place.setScale(self.scale)
        self._place.setScissor(self.root, Point3(x, 0, -(y + height)), Point3(x + width, 0, -y))
        self.arrow = self._arrow()

    def _middle(self, data) -> tuple[float, float] | None:
        """Where the large map stays, if all there is to see fits on it
        (None: it goes with the player)."""
        rects = [fixture.rect for fixture in data.fixtures] + list(data.partitions)
        if self.box != LARGE_MAP or not rects:
            return None
        left, top = min(r[0] for r in rects), min(r[1] for r in rects)
        right, bottom = max(r[0] + r[2] for r in rects), max(r[1] + r[3] for r in rects)
        if (right - left) * self.scale > self.box[2] or (bottom - top) * self.scale > self.box[3]:
            return None
        return (left + right) / 2, (top + bottom) / 2

    def _arrow(self):
        from panda3d.core import Geom, GeomNode, GeomTriangles, GeomVertexData, GeomVertexFormat, GeomVertexWriter

        data = GeomVertexData("arrow", GeomVertexFormat.getV3(), Geom.UHStatic)
        writer = GeomVertexWriter(data, "vertex")
        for x, z in ((0, 9), (-6, -7), (0, -3), (6, -7)):  # up: the way it points
            writer.addData3(x, 0, z)
        triangles = GeomTriangles(Geom.UHStatic)
        triangles.addVertices(0, 1, 2)
        triangles.addVertices(0, 2, 3)
        geom = Geom(data)
        geom.addPrimitive(triangles)
        node = GeomNode("arrow")
        node.addGeom(geom)
        arrow = self.root.attachNewNode(node, 2)
        arrow.setColor(*(c / 255 for c in PLAYER), 1)
        arrow.setTwoSided(True)
        return arrow

    def _draw_campus(self):
        """M1c-7c: the campus from above in the ground floor's map px, once,
        under the floors' pictures: the paving inside the wall, the lawns,
        the track and the courts, the pond, the buildings, the trees."""
        import campus_plan as cp

        node = self._place.attachNewNode("campus", -1)

        def card(rect, color):
            self.card(cp.to_map_rect(rect), color, node)

        card(cp.CAMPUS, PAVED)
        for _, rect in cp.LAWNS:
            card(rect, LAWN)
        track = cp.TRACK
        for rect in _stadium(track, track.outer_radius):
            card(rect, TRACK)
        card(track.sprint_rect, TRACK)
        for rect in _stadium(track, track.inner_radius):
            card(rect, LAWN)
        for court in cp.COURTS:
            card(court.rect, COURT)
        for obstacle in cp.obstacles():
            if obstacle.kind == "water":
                card(obstacle.rect, WATER)
        for building in cp.BUILDINGS:
            for part in building.parts:
                card(part, BUILDING)
        for x, y in (*cp.TREE_ROWS, *cp.TREE_PITS, *cp.TREES):
            card((x - 1.2, y - 1.2, x + 1.2, y + 1.2), TREE)
        node.flattenStrong()
        return node

    def _draw(self, data):
        """The whole place in its own px, once (one node)."""
        node = self._place.attachNewNode("drawn")
        self.card(data.walkable_bounds, FLOOR, node)
        for index, step in enumerate(data.steps):
            self.card(step.rect, STEPS[index % 2], node)
        for fixture in data.fixtures:
            self.card(fixture.rect, WALL if "wall" in fixture.kind else FIXTURE, node)
        for rect in data.walls:
            self.card(rect, WALL, node)
        for rect in data.partitions:
            self.card(rect, PARTITION, node)
        for stall in data.stalls:
            self.card(stall.door_rect, DOOR, node)
        node.flattenStrong()
        return node


def _stadium(track, radius: float) -> list[tuple[float, float, float, float]]:
    """The track's oval out to ``radius`` from its curves' middles, in
    strips STRIP_M deep (campus metres)."""
    from math import sqrt

    mx, my = track.middle
    half = track.straight / 2
    out, y = [], my - radius
    while y < my + radius - 1e-9:
        top = min(y + STRIP_M, my + radius)
        nearest = min(abs(y - my), abs(top - my)) if not (y <= my <= top) else 0.0
        reach = sqrt(max(0.0, radius * radius - nearest * nearest))
        out.append((mx - half - reach, y, mx + half + reach, top))
        y = top
    return out
