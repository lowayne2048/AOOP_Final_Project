"""G4-9 (the user): the mechanics are too many to try out by hand, so the
developer tools (``--debug`` or ``--speed``) put the game, at a letter's
press, where one of them can be tried: a cramp now, a false alarm, the
true urgency high, the break all but over (G4-9a); somewhere to stand
(G4-9b).

Each is a ``Scenario`` (Strategy): its ``key`` (a letter the game itself
does not use), its ``name`` and ``apply(manager)``, which says what it did
(None: not now, no game being played). They write to the game as the
developer tools do (frozen urgency, the clock): nothing of it is drawn
from the game's random numbers, and none of it ever happens without them.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod


class Scenario(ABC):
    key = ""
    name = ""

    def apply(self, manager) -> str | None:
        """Put the game there; what it did (None: no game being played)."""
        from scenes import GameState

        if manager.state not in (GameState.PLAYING, GameState.PAUSED) or manager.felt is None or manager.urgency is None:
            return None
        return self._apply(manager)

    @abstractmethod
    def _apply(self, manager) -> str:
        ...


class Cramp(Scenario):
    """A cramp at once (its omen first: the rumble, the trembling)."""

    key, name = "c", "絞痛（先預兆）"

    def _apply(self, manager) -> str:
        manager.felt.cramps.come_now()
        return self.name


class FalseAlarm(Scenario):
    key, name = "v", "假警報（有預兆）"

    def _apply(self, manager) -> str:
        manager.felt.false_alarm.start(told=True)
        return self.name


class Bump(Scenario):
    key, name = "b", "撞到暴衝"

    def _apply(self, manager) -> str:
        manager.felt.bumped()
        return self.name


class TrueUrgency(Scenario):
    """The true urgency (lasting, nothing for a while) to each of LEVELS in
    turn."""

    key, name = "u", "真便意"
    LEVELS = (50.0, 80.0, 95.0)

    def __init__(self) -> None:
        self.next = 0

    def _apply(self, manager) -> str:
        level = self.LEVELS[self.next]
        self.next = (self.next + 1) % len(self.LEVELS)
        urgency = manager.urgency
        urgency.base_urgency, urgency.temporary_urgency = level, 0.0
        return f"{self.name} {level:.0f}%"


class OutOfTheAnus(Scenario):
    """A cramp at its highest and the slime out of the anus: moving, it
    stays out (3 s: a failure); still, it goes back in."""

    key, name = "o", "史萊姆掉出肛門"
    CRAMP_S = 20.0

    def _apply(self, manager) -> str:
        felt = manager.felt
        cramps = felt.cramps
        if cramps.now is None:
            cramps.start()
        cramps.now.level = felt.settings.cramp_level[1]
        cramps.now.length_s = cramps.now.since_s + self.CRAMP_S
        felt.value = felt.target = 103.0
        return self.name


class BellSoon(Scenario):
    key, name = "n", "下課剩 15 秒"
    LEFT_S = 15.0

    def _apply(self, manager) -> str:
        manager.break_s = max(manager.break_s, manager.break_length_s - self.LEFT_S)
        return self.name


# --- G4-9b: somewhere to stand ---------------------------------------------------


class Teleport(Scenario):
    """The player put somewhere at once (off the toilet, off the stairs,
    on any floor), facing a way; what is there is as it was. A restroom is
    one of the floor the player is on (the home floor's from the roof)."""

    def _apply(self, manager) -> str:
        from floor_scene import FloorScene

        if not isinstance(manager.current_scene, FloorScene):
            return "不在大地圖上"
        return self._go(manager, manager.current_scene)

    @abstractmethod
    def _go(self, manager, scene) -> str:
        ...

    @staticmethod
    def put(manager, scene, floor: int, point, toward) -> None:
        """On ``floor``, the player's middle at ``point``, facing ``toward``
        (a point, or a direction as (dx, dy) given as ``("way", dx, dy)``)."""
        if toward[0] == "way":
            dx, dy = toward[1], toward[2]
        else:
            dx, dy = toward[0] - point[0], toward[1] - point[1]
        manager.stand_up()
        scene.go_to_floor(floor)
        player = manager.player
        player.yaw_deg, player.pitch_deg = math.degrees(math.atan2(dy, dx)), 0.0
        player.stagger_s = 0.0
        player.set_body(player.body)  # (turned to it)
        player.position.update(point[0] - player.width / 2, point[1] - player.height / 2)

    @staticmethod
    def room(manager, scene, own: bool):
        """The player's own (or the other gender's) restroom (FloorRestroom)
        and its floor."""
        from caught import other_kind
        from map_data import FLOORS, HOME_FLOOR, restroom_kind

        floor = manager.floor if manager.floor in FLOORS else HOME_FLOOR
        other = other_kind(manager.player.gender)
        room = next(room for room in scene.plans[floor].npc_restrooms if (restroom_kind(room.room_id) != other) == own)
        return room, floor

    @staticmethod
    def stalls(scene, room, floor) -> list:
        return [scene.maps[floor].stall_manager.get_stall(config.stall_id) for config in room.map.stalls]

    @classmethod
    def empty_stall(cls, manager, scene, own: bool) -> str | None:
        """Into an empty stall of the restroom (one nobody is lined up for
        first, its door shut first; a door swinging shuts by itself): which
        is said; None: none empty."""
        room, floor = cls.room(manager, scene, own)
        lines = {queue.stall: len(queue) for traffic in manager.school.traffic_at(room.room_id) for queue in traffic.queues}
        empty = [
            stall for stall in cls.stalls(scene, room, floor)
            if stall.can_use() and not stall.clogged
        ]
        if not empty:
            return None
        stall = min(empty, key=lambda stall: (lines.get(stall, 0), not stall.door.is_fully_closed, stall.stall_id))
        inward = stall.inward_direction
        # by the toilet, where its user stands (clear of the door's swing)
        cls.put(manager, scene, floor, stall.npc_use_point, ("way", -inward[0], -inward[1]))
        return stall.stall_id


class IntoOwnStall(Teleport):
    """In an empty stall of the player's own restroom, its door shut."""

    key, name = "t", "自己廁所的空隔間"

    def _go(self, manager, scene) -> str:
        stall = self.empty_stall(manager, scene, own=True)
        return "沒有空隔間" if stall is None else f"{self.name} {stall}"


class OtherEntrance(Teleport):
    """Just inside the other gender's restroom, facing its stalls."""

    key, name = "x", "異性廁所入口"

    def _go(self, manager, scene) -> str:
        room, floor = self.room(manager, scene, own=False)
        points = [config.interaction_point for config in room.map.stalls]
        toward = (sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points))
        self.put(manager, scene, floor, room.map.npc_layout.entry, toward)
        return self.name


class IntoOtherStall(Teleport):
    """In an empty stall of the other gender's restroom, the break all but
    over (the clearing out, the bell)."""

    key, name = "y", "異性廁所的空隔間，下課剩 25 秒"
    LEFT_S = 25.0

    def _go(self, manager, scene) -> str:
        stall = self.empty_stall(manager, scene, own=False)
        if stall is None:
            return "沒有空隔間"
        manager.break_s = max(manager.break_s, manager.break_length_s - self.LEFT_S)
        return f"{self.name}（{stall}）"


class LongestLine(Teleport):
    """At the back of the longest line (with room) of the player's own
    restroom, in its circle: lined up from the next frame."""

    key, name = "q", "最長隊伍的隊尾"

    def _go(self, manager, scene) -> str:
        room, floor = self.room(manager, scene, own=True)
        found = [
            (len(queue), queue.stall.stall_id, queue, point)
            for traffic in manager.school.traffic_at(room.room_id)
            for queue in traffic.queues
            if (point := traffic.lines.join_point(queue)) is not None
        ]
        if not found:
            return "沒有排得進去的隊伍"
        length, stall_id, queue, point = max(found, key=lambda entry: (entry[0], entry[1]))
        direction = queue.line.direction
        self.put(manager, scene, floor, point, ("way", -direction[0], -direction[1]))
        return f"{self.name}（{stall_id}，前面 {length} 人）"


class Clogged(Teleport):
    """Two stalls of the player's own restroom clogged (nobody in them),
    the player at the door of the first."""

    key, name = "g", "兩間馬桶阻塞"
    COUNT = 2

    def _go(self, manager, scene) -> str:
        from stall import Availability

        room, floor = self.room(manager, scene, own=True)
        stalls = [
            stall for stall in self.stalls(scene, room, floor)
            if stall.occupant is None and stall.availability is Availability.AVAILABLE
        ][: self.COUNT]
        if not stalls:
            return "沒有能阻塞的隔間"
        for stall in stalls:
            stall.clog()
        first = stalls[0]
        self.put(manager, scene, floor, first.interaction_point, ("way", *first.inward_direction))
        return f"{self.name}（{'、'.join(stall.stall_id for stall in stalls)}）"


class Roof(Teleport):
    key, name = "h", "頂樓"

    def _go(self, manager, scene) -> str:
        from floor_plan import ROOF

        x, y, width, height = scene.plans[ROOF].map.walkable_bounds
        self.put(manager, scene, ROOF, (x + width / 2, y + height / 2), ("way", 0.0, 1.0))
        return self.name


class Track(Teleport):
    """On the running track's south straight, facing along it."""

    key, name = "j", "校園跑道"

    def _go(self, manager, scene) -> str:
        import campus_plan
        from map_data import FLOORS

        track = campus_plan.TRACK
        point = campus_plan.to_map(track.middle_x, track.south + track.width / 2)
        self.put(manager, scene, min(FLOORS), point, ("way", 1.0, 0.0))
        return self.name


def every_scenario() -> list[Scenario]:
    return [
        Cramp(), FalseAlarm(), Bump(), TrueUrgency(), OutOfTheAnus(), BellSoon(),
        IntoOwnStall(), OtherEntrance(), IntoOtherStall(), LongestLine(), Clogged(), Roof(), Track(),
    ]


class Scenarios:
    """The letters and what each does (one each)."""

    def __init__(self) -> None:
        self.all = {scenario.key: scenario for scenario in every_scenario()}

    def press(self, key: str, manager) -> str | None:
        """``key`` (a Panda3D button name) pressed: what it did ("" when it
        is not one of these; None when no game is being played)."""
        scenario = self.all.get(key)
        if scenario is None:
            return ""
        return scenario.apply(manager)

    def help_lines(self, each: int = 4) -> list[str]:
        """The letters and their names, ``each`` to a line."""
        items = [f"{key.upper()} {scenario.name}" for key, scenario in self.all.items()]
        return ["　".join(items[i:i + each]) for i in range(0, len(items), each)]
