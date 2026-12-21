"""A2c: the developer tools of the 3D view (main.py --debug, --speed).

Keys (number row, only with the tools on; 1 to 6 as in debug_tools.py):

    1  overlay on / off        4  slower        7  shadows on / off
    2  pause / go on           5  faster        8  per-pixel lighting on / off
    3  one frame (paused)      6  urgency       9  a screenshot

The time is debug_tools.DebugClock's: fixed 1/60 s frames, several of them
per drawn frame when fast. ``people_of`` and ``panel_lines`` read the game;
DebugView draws them: a panel bottom left (M5-2a: with how many of each class
of the player's floor are where; M5-2b.1: and how many went to another floor's
restroom or came from one; M5-2c-1: and what those who found a restroom of the
floor full did), over each NPC in sight its number (M5-2a:
the pupil's, ``2-1-66``: class 2-1, row 6 from the blackboard, seat 6 from
the windows) and what it is doing (M5-2b: and the floor it is going to, if
not this one; M5-2c-1: and what it did on finding a restroom full), and on the small map (larger then) every NPC here, its
way, who it is blocked by, the lanes and the places in line. Only the pause
and the frozen urgency act on the game.
"""

from __future__ import annotations

import itertools
from collections import Counter
from dataclasses import dataclass
from time import monotonic

from debug_tools import DebugClock
from frontend3d.screen2d import Layer, fitted
from map_data import floor_of
from npc_trip import TripPhase
from stall_queue import PLAYER

PHASES = {
    TripPhase.TO_RESTROOM: "前往廁所",
    TripPhase.QUEUED: "排隊",
    TripPhase.TO_STALL: "走向隔間",
    TripPhase.OPENING_DOOR: "推門",
    TripPhase.ENTERING: "進隔間",
    TripPhase.USING: "使用中",
    TripPhase.OPENING_TO_LEAVE: "開門要出來",
    TripPhase.STEPPING_OUT: "踏出隔間",
    TripPhase.TO_EXIT: "離開廁所",
    TripPhase.TO_CLASSROOM: "回教室",
}
SAID_S = 3.0  # G4-9: what a scenario did, this long on the panel
KEY_LINES = ("1 顯示　2 暫停　3 逐幀　4／5 慢／快　6 便意", "7 陰影　8 逐像素光照　9 截圖　M 地圖")

WHITE, DARK = (255, 255, 255), (20, 24, 30, 205)
LANE, SPOT, GAP, SPACE = (120, 128, 140), (20, 140, 70), (230, 140, 20), (190, 150, 30)
ROUTE, FOUND_WAY, DETOUR, BLOCKED = (50, 100, 225), (160, 40, 200), (230, 120, 10), (220, 30, 30)
BODY = {"male": (30, 60, 130), "female": (170, 40, 100)}

TEXT_PX, LINE_PX, PANEL_X, PANEL_BOTTOM = 16, 23, 12, 708
# G4-2: the true urgency (the gut of the HUD is not): a bar top right,
# under the floor and the clock, the lasting part and a while's, red from
# hud3d.WARNING_AT; the numbers under it.
TRUE_BAR = (940, 104, 300, 20)
TRUE_TEXT_PX = 18
LASTING, A_WHILE, ALARM = (55, 125, 205), (235, 135, 45), (205, 50, 50)
NAME_PX, NUMBER_PX = 15, 13  # over a head; on the map (its own px)
OVER_HEAD_M = 0.12


@dataclass(frozen=True)
class Person:
    """What there is to show of an NPC (places in the map's px)."""

    npc: object
    number: str
    label: str
    middle: tuple[float, float]
    detour: tuple[tuple[float, float], ...]
    route: tuple[tuple[float, float], ...]  # on from the detour's end
    found_way: bool  # R1d-3c: A* found it, round someone
    blocked_by: tuple[float, float] | None
    passing_through: bool


def who(npc) -> str:
    """What an NPC is called here: the pupil it is (M5-2a), else the number
    of its id."""
    pupil = getattr(npc, "looks_like", None)
    return pupil.npc_id if pupil is not None else npc.npc_id.rsplit("-", 1)[-1]


def class_lines(manager) -> list[str]:
    """M5-2a: each class of the player's floor: in the room now, out of it
    (on their way), how many left it and came back this break."""
    ways = manager.school.floor_ways.get(manager.floor)
    if ways is None or not ways.rosters:
        return []
    from class_roster import Whereabouts

    cells = [
        f"{number}班 {roster.in_the_room}／{roster.count(Whereabouts.AWAY)}（出{roster.left} 回{roster.returned}）"
        for number, roster in sorted(ways.rosters.items())
    ]
    return [f"{manager.floor}F 在教室／在外（出去、回來）", "　".join(cells[:3]), "　".join(cells[3:])]


def floor_moves_line(manager) -> list[str]:
    """M5-2b.1: how many of the player's floor went to another floor's
    restroom this break (setting off, or on finding this one full, M5-1),
    and how many came from another floor to this one's; M5-2c-1: what those
    who found a restroom of the floor full did; M5-2c-2: how many of those
    moving on had come from another floor."""
    journeys = [
        traffic.outside
        for room_id, traffic in manager.school.traffic.items()
        if floor_of(room_id) == manager.floor and hasattr(traffic.outside, "sent_straight")
    ]
    if not journeys:
        return []
    straight = sum(journey.sent_straight for journey in journeys)
    on = sum(journey.sent_on for journey in journeys)
    came = sum(journey.came_in for journey in journeys)
    again = sum(journey.sent_again for journey in journeys)
    counts = sum((journey.full_counts for journey in journeys), Counter())
    full = "、".join(f"{label} {counts[label]}" for label in FULL_CHOICES)
    return [
        f"{manager.floor}F 去別層 {straight + on}（出發就去 {straight}、到了才換 {on}，其中再換 {again}）／從別層來 {came}",
        f"{manager.floor}F 看到很滿：{full}",
    ]


# M5-2c-1: what those who find a restroom full do, as the panel counts them.
FULL_CHOICES = ("插隊", "回教室", "改去別層", "排隊")


def remembered(lines: dict[int, int]) -> str:
    """M5-2c-2: what someone remembered of other floors' restrooms
    (floor: how many in line) when judging, as their label shows it."""
    if not lines:
        return ""
    return "（記得 " + "、".join(f"{floor}F {line} 人" for floor, line in sorted(lines.items())) + "）"


def true_urgency(manager) -> tuple[float, float, str, str, str] | None:
    """G4-2: the urgency as it is (%: lasting, a while's; to 0.1), not
    the HUD's gut; G4-4: and the break's clock (the HUD has none); G4-6:
    and the felt one (what the gut shows), what is on and how long it has
    been over 100; G4-8: the achievements reached this game ("": none);
    None: no one is being played."""
    from frontend3d.hud3d import break_clock
    from scenes import StartScene

    urgency = manager.urgency
    if urgency is None or isinstance(manager.current_scene, StartScene):
        return None
    clock = break_clock(manager.break_number, manager.break_left_s)
    names = manager.rewards.achievements.names
    achieved = f"成就：{'、'.join(names)}" if names else ""
    return round(urgency.base_urgency, 1), round(urgency.temporary_urgency, 1), clock, felt_line(manager.felt), achieved


def felt_line(felt) -> str:
    """G4-6: ``假 87%　絞痛、撞到　超過 100：1.2 秒`` (what the gut shows);
    G4-7: the omen, a false alarm, a reward's ease among what is on."""
    if felt is None:
        return ""
    on = "、".join(felt.doing())
    if not felt.cramping:
        on = (on + "　" if on else "") + f"下次絞痛 {max(0.0, felt.cramps.until_s):.0f} 秒"
    over = f"　超過 100：{felt.over_s:.1f} 秒" if felt.over_s > 0 else ""
    return f"假 {felt.value:.0f}%　{on}{over}"


def people_of(manager) -> list[Person]:
    """Every NPC where the player is, in sight or not."""
    location, player = manager.player_location(), manager.player
    people = []
    choices = {
        trip: choice.label + remembered(traffic.outside.full_memory.get(trip, {}))
        for traffic in manager.school.traffic.values()
        for trip, choice in getattr(traffic.outside, "full_choices", {}).items()
    }
    for traffic in manager.school.traffic.values() if location is not None else ():
        for trip in traffic.trips:
            npc, walker = trip.npc, trip.walker
            if manager.school.space_of(npc.location) != location:
                continue
            number = who(npc)
            label, blocker, place = f"{number} {PHASES[trip.phase]}", walker.blocked_by, None
            going = floor_of(traffic.restroom_id)
            if floor_of(npc.location) != going:  # M5-1, M5-2b: up or down the stairs
                label += f" → {going}F"
            if trip in choices:  # M5-2c-1
                label += f"　看到很滿：{choices[trip]}"
            if blocker is PLAYER:
                label += f"　被玩家擋 {walker.blocked_s:.1f} 秒"
                place = tuple(player.rect.center) if player is not None else None
            elif blocker is not None:
                label += f"　被 {who(blocker)} 擋 {walker.blocked_s:.1f} 秒"
                place = tuple(blocker.position)
            people.append(Person(
                npc, number, label, tuple(npc.position), tuple(tuple(p) for p in walker.detour),
                tuple(tuple(p) for p in walker.waypoints), getattr(walker, "on_found_way", False),
                place, walker.passing_through,
            ))
    return people


class DebugTools3D:
    """The keys, the time and whether the overlay is on."""

    def __init__(self, seed: int | None = None, speed: int = 1, shadows=None, per_pixel=None,
                 screenshot=None) -> None:
        """``shadows``, ``per_pixel``, ``screenshot``: what 7, 8 and 9 do."""
        self.clock = DebugClock(speed)
        self.seed = seed
        self.overlay = True
        self.actions = {
            "1": self._toggle_overlay, "2": self.clock.toggle_pause, "3": self.clock.step,
            "4": self.clock.slower, "5": self.clock.faster, "7": shadows, "8": per_pixel, "9": screenshot,
        }
        # G4-9: a letter puts the game where a mechanic can be tried
        # (debug_scenarios); what it did is shown SAID_S
        from debug_scenarios import Scenarios

        self.scenarios = Scenarios()
        self.said: str | None = None
        self.said_at = 0.0

    def _toggle_overlay(self) -> None:
        self.overlay = not self.overlay

    def press(self, name: str, manager) -> bool:
        """Act on a key; True if it was one of these (the game ignores it)."""
        if name == "6":
            manager.urgency_frozen = not manager.urgency_frozen
            return True
        did = self.scenarios.press(name, manager)
        if did != "":
            self.said, self.said_at = f"情境：{did or '不在遊戲中'}", monotonic()
            return True
        action = self.actions.get(name)
        if action is not None:
            action()
        return name in self.actions

    def panel_lines(self, manager, drawing: list[str]) -> list[str]:
        """The panel, ``drawing`` (how it is being drawn) over the keys."""
        location, player = manager.player_location(), manager.player
        here = [npc for npc in manager.school.all_npcs() if npc.location == location] if location is not None else []
        overlaps = sum(a.rect.colliderect(b.rect) for a, b in itertools.combinations(here, 2))
        passes = sum(traffic.pass_throughs for traffic in manager.school.traffic.values())
        elapsed = manager.attempt.elapsed_s if manager.attempt is not None else 0.0
        lines = [
            f"時間 {elapsed:.1f} 秒　{self.clock.speed} 倍速" + ("　暫停中" if self.clock.paused else ""),
            f"種子 {'未指定' if self.seed is None else self.seed}　位置 {location or '無'}",
            f"NPC {len(here)} 人　重疊 {overlaps} 對　穿過 {passes} 次",
            "便意：凍結" if manager.urgency_frozen else "便意：進行中",
        ]
        if player is not None:
            x, y = player.rect.center
            lines.append(f"玩家 ({x}, {y})　朝向 {player.yaw_deg:.0f}°　俯仰 {player.pitch_deg:.0f}°")
        if self.said is not None and monotonic() - self.said_at < SAID_S:
            lines.append(self.said)
        return [*lines, *class_lines(manager), *floor_moves_line(manager), *drawing, *KEY_LINES,
                *self.scenarios.help_lines()]


class Texts:
    """Lines of text that are kept and only set again when they change."""

    def __init__(self, parent, font, height: float, color=WHITE, behind=None) -> None:
        self.parent, self.font, self.height, self.color, self.behind = parent, font, height, color, behind
        self.nodes: list = []

    def show(self, items: list[tuple[str, float, float]]) -> None:
        """Each text with its middle at x, its foot at y (px)."""
        while len(self.nodes) < len(items):
            self.nodes.append(self.parent.attachNewNode(self._text()))
            self.nodes[-1].setScale(self.height)
        for node, (text, x, y) in zip(self.nodes, items):
            if node.node().getText() != text:
                node.node().setText(text)
            node.setPos(x, 0, -y + 0.25 * self.height)
            node.show()
        for node in self.nodes[len(items):]:
            node.hide()

    def width(self, text: str) -> float:
        return self._text(text).getWidth() * self.height

    def _text(self, text: str = ""):
        from panda3d.core import TextNode

        node = TextNode("text")
        node.setFont(self.font)
        node.setAlign(TextNode.ACenter)
        node.setTextColor(*(c / 255 for c in self.color), 1)
        if self.behind is not None:
            node.setCardColor(*(c / 255 for c in self.behind))
            node.setCardAsMargin(0.3, 0.3, 0.0, 0.0)
        node.setText(text)
        return node


class DebugView(Layer):
    """Draws the tools over the 3D view and on the small map."""

    def __init__(self, render2d, map_view, font=None) -> None:
        super().__init__(render2d, "debug", 45, font)
        self.map_view = map_view
        self.panel = self.root.attachNewNode("panel")
        self.names = Texts(self.root.attachNewNode("names"), self.font, NAME_PX, behind=DARK)
        self.names.parent.setBin("fixed", 39)  # under the HUD and the map
        self.on_map = map_view.layer("debug")
        self.drawn = None  # the map's lines, made anew each frame
        self.numbers = Texts(self.on_map.attachNewNode("numbers", 1), self.font, NUMBER_PX, (150, 20, 20))
        self._lines: list[str] = []
        self.true_bar = self.root.attachNewNode("true urgency")
        self._true: tuple | None = None

    def show(self, on: bool, manager, view, lens, lines: list[str], size: tuple[int, int]) -> None:
        """``view``: the View3D (whose people these are), ``lens``: its
        camera's."""
        self.map_view.enlarge(on)
        if not on or min(size) <= 0:
            self.root.hide()
            self.on_map.hide()
            return
        self.root.show()
        self.on_map.show()
        self.fit(size)
        if lines != self._lines:
            self._lines = lines
            self._draw_panel(lines)
        self._draw_true_urgency(true_urgency(manager))
        people = people_of(manager)
        self.names.show(self.name_places(people, view, lens, size))
        if self.map_view.on:
            self._draw_map(manager, people)

    def _draw_true_urgency(self, true: tuple[float, float, str, str, str] | None) -> None:
        """G4-2: the bar of ``true`` (lasting, a while's: %; the break's
        clock), drawn again only when it changes."""
        if true == self._true:
            return
        self._true = true
        self.true_bar.getChildren().detach()
        if true is None:
            return
        from frontend3d.hud3d import PALE, WARNING_AT

        lasting, a_while, clock, felt, achieved = true
        x, y, width, height = TRUE_BAR
        self.card((x - 2, y - 2, width + 4, height + 4), PALE, self.true_bar)
        self.card((x, y, width, height), (45, 50, 58), self.true_bar)
        lasting_px = round(width * min(lasting, 100.0) / 100)
        while_px = round(width * min(a_while, max(0.0, 100.0 - lasting)) / 100)
        if lasting_px:
            self.card((x, y, lasting_px, height), ALARM if lasting + a_while >= WARNING_AT else LASTING, self.true_bar)
        if while_px:
            self.card((x + lasting_px, y, while_px, height), A_WHILE, self.true_bar)
        self.text(
            f"實際 {lasting + a_while:.1f}%（永久 {lasting:.1f}＋暫時 {a_while:.1f}）",
            x + width, y + height + 22, TRUE_TEXT_PX, WHITE, "right", DARK, into=self.true_bar,
        )
        self.text(clock, x + width, y + height + 50, TRUE_TEXT_PX, WHITE, "right", DARK, into=self.true_bar)
        if felt:  # G4-6: the felt urgency (the gut's), what is on
            self.text(felt, x + width, y + height + 78, TRUE_TEXT_PX, WHITE, "right", DARK, into=self.true_bar)
        if achieved:  # G4-8
            self.text(achieved, x + width, y + height + 106, TRUE_TEXT_PX, WHITE, "right", DARK, into=self.true_bar)

    def _draw_panel(self, lines: list[str]) -> None:
        self.panel.getChildren().detach()
        texts = Texts(self.panel, self.font, TEXT_PX)
        widths = [texts.width(line) for line in lines]
        top = PANEL_BOTTOM - LINE_PX * len(lines) - 10
        self.card((PANEL_X, top, max(widths) + 20, PANEL_BOTTOM - top), DARK, self.panel)
        texts.show([
            (line, PANEL_X + 10 + width / 2, top + 3 + LINE_PX * (row + 1))
            for row, (line, width) in enumerate(zip(lines, widths))
        ])

    def name_places(self, people: list[Person], view, lens, size) -> list[tuple[str, float, float]]:
        """The label of each NPC in sight over its head, on the game's
        screen; the nearest first, a farther one up until clear of them."""
        from panda3d.core import Point2, Point3

        scale, left, top = fitted(size)
        seen = []
        for person in people:
            node = view.npcs.get(person.npc.npc_id)
            if node is None or node.isHidden():
                continue
            head = Point3(0, 0, view.figures[person.npc.npc_id].look.height + OVER_HEAD_M)
            place, spot = view.camera.getRelativePoint(node, head), Point2()
            if lens.project(place, spot):
                x = ((spot.x + 1) / 2 * size[0] - left) / scale
                y = ((1 - spot.y) / 2 * size[1] - top) / scale
                seen.append((place.y, person.label, x, y))
        placed: list[tuple[str, float, float, float]] = []
        for _, label, x, y in sorted(seen):
            wide = self.names.width(label) + 0.6 * NAME_PX
            for _, other_x, other_y, other_wide in sorted(placed, key=lambda item: -item[2]):
                if abs(x - other_x) < (wide + other_wide) / 2 and abs(y - other_y) < 1.6 * NAME_PX:
                    y = other_y - 1.6 * NAME_PX
            placed.append((label, x, y, wide))
        return [(label, x, y) for label, x, y, _ in placed]

    # --- on the map (its own px) ---

    def _draw_map(self, manager, people: list[Person]) -> None:
        from panda3d.core import LineSegs

        thin, thick = LineSegs("thin"), LineSegs("thick")
        thin.setThickness(1)
        thick.setThickness(2.5)

        def line(segs, color, points) -> None:
            segs.setColor(*(c / 255 for c in color), 1)
            for index, (x, y) in enumerate(points):
                (segs.drawTo if index else segs.moveTo)(x, 0, -y)

        def box(segs, color, x, y, width, height) -> None:
            line(segs, color, ((x, y), (x + width, y), (x + width, y + height), (x, y + height), (x, y)))

        for traffic in manager.school.traffic_at(manager.player_location()):
            if getattr(traffic.ways, "polylines", None) is None:
                continue
            for points in traffic.ways.polylines():
                line(thin, LANE, points)
            space = getattr(traffic, "queue_space", None)
            for rect in space.rects() if space is not None else ():
                box(thin, SPACE, *rect)
            for queue in traffic.queues:
                for index in range(queue.capacity):
                    x, y = queue.spot(index)
                    box(thin, SPOT, x - 3, y - 3, 6, 6)
                gap = queue.gap_point()
                if gap is not None:
                    box(thick, GAP, gap[0] - 8, gap[1] - 8, 16, 16)
        for person in people:
            box(thick, BLOCKED if person.passing_through else BODY[person.npc.gender], *person.npc.rect)
            way = (person.middle, *person.detour)
            if person.detour:
                line(thick, DETOUR, way)
            if person.route:
                line(thick if person.found_way else thin, FOUND_WAY if person.found_way else ROUTE,
                     (way[-1], *person.route))
            if person.blocked_by is not None:
                line(thick, BLOCKED, (person.middle, person.blocked_by))
        if self.drawn is not None:
            self.drawn.removeNode()
        self.drawn = self.on_map.attachNewNode("lines", 0)
        self.drawn.attachNewNode(thin.create())
        self.drawn.attachNewNode(thick.create())
        self.numbers.show([
            (p.number, p.npc.rect.right + 8, p.middle[1] + NUMBER_PX / 2) for p in people
        ])
