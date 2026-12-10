from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum, auto
from math import hypot
from typing import TYPE_CHECKING

from map_data import Point, StallConfig
from restroom_layout import QueueLine
from stall_door import DEFAULT_STALL_DOOR_SETTINGS, DoorMotionState, StallDoor

if TYPE_CHECKING:
    from npc import NPC


class Availability(Enum):
    AVAILABLE = auto()
    OUT_OF_ORDER = auto()
    CLEANING = auto()


class DoorState(Enum):
    OPEN = auto()
    CLOSED = auto()
    OPENING = auto()
    CLOSING = auto()
    BLOCKED = auto()


class LockState(Enum):
    LOCKED = auto()
    UNLOCKED = auto()


class EventCode(Enum):
    SMOKE = auto()
    EATING = auto()


class NPCReactionCode(Enum):
    ACKNOWLEDGED = auto()
    STARTLED = auto()
    DISTURBED = auto()


class ResultCode(Enum):
    KNOCK_EMPTY = auto()
    KNOCK_OCCUPIED = auto()
    DOOR_LOCKED = auto()
    DOOR_OPENED = auto()
    ALREADY_OPEN = auto()
    DOOR_CLOSED = auto()
    ALREADY_CLOSED = auto()
    DOOR_MUST_BE_CLOSED = auto()
    DOOR_LOCKED_SUCCESSFULLY = auto()
    DOOR_UNLOCKED = auto()
    ALREADY_LOCKED = auto()
    ALREADY_UNLOCKED = auto()
    OCCUPANT_SET = auto()
    OCCUPANT_CLEARED = auto()
    AVAILABILITY_CHANGED = auto()
    ALREADY_AVAILABLE = auto()
    STALL_UNAVAILABLE = auto()
    STALL_OCCUPIED = auto()
    STALL_IN_USE = auto()
    STALL_NOT_MANAGED = auto()
    WRONG_RESTROOM = auto()
    NPC_ALREADY_IN_STALL = auto()
    OCCUPANT_REQUIRED = auto()
    OCCUPANT_MISMATCH = auto()
    NOT_INSIDE_STALL = auto()
    TOO_FAR_FROM_TOILET = auto()
    DOOR_MUST_BE_LOCKED = auto()
    PLAYER_CAN_USE = auto()


@dataclass(frozen=True)
class NPCReaction:
    result_code: NPCReactionCode
    message: str
    event_codes: tuple[EventCode, ...] = ()


@dataclass(frozen=True)
class InteractionResult:
    success: bool
    result_code: ResultCode
    message: str
    state_changed: bool
    npc_reaction: NPCReaction | None = None


class Stall:
    # How close (centre to toilet edge) the player must be to use it.
    TOILET_REACH = 36.0

    def __init__(
        self,
        config: StallConfig,
        *,
        availability: Availability = Availability.AVAILABLE,
        door_state: DoorState = DoorState.CLOSED,
        lock_state: LockState = LockState.UNLOCKED,
    ) -> None:
        self._stall_id = config.stall_id
        self._restroom_id = config.restroom_id
        self._availability = availability
        self._lock_state = lock_state
        self._occupant: NPC | None = None
        self._door_rect = config.door_rect
        self._door = StallDoor(
            config.door_rect,
            hinge_position=config.hinge_position,
            hinge_side=config.hinge_side,
            inward_direction=config.inward_direction,
            settings=DEFAULT_STALL_DOOR_SETTINGS,
            initial_angle_deg=(
                DEFAULT_STALL_DOOR_SETTINGS.max_open_angle_deg
                if door_state is DoorState.OPEN
                or availability is Availability.CLEANING
                else 0.0
            ),
        )
        self._interaction_point = config.interaction_point
        self._inside_interaction_point = config.inside_interaction_point
        self._interior_rect = config.interior_rect
        self._interaction_radius = config.interaction_radius
        self._inward_direction = config.inward_direction
        self._toilet_rect = config.toilet_rect
        self._npc_use_point = config.npc_use_point
        self._queue_line = config.queue

    @property
    def stall_id(self) -> str:
        return self._stall_id

    @property
    def restroom_id(self) -> str:
        return self._restroom_id

    @property
    def availability(self) -> Availability:
        return self._availability

    @property
    def door_state(self) -> DoorState:
        if self._door.is_fully_open:
            return DoorState.OPEN
        return {
            DoorMotionState.OPENING: DoorState.OPENING,
            DoorMotionState.CLOSING: DoorState.CLOSING,
            DoorMotionState.BLOCKED: DoorState.BLOCKED,
            DoorMotionState.CLOSED: DoorState.CLOSED,
            DoorMotionState.OPEN: DoorState.OPEN,
        }[self._door.motion_state]

    @property
    def door(self) -> StallDoor:
        return self._door

    @property
    def door_angle_deg(self) -> float:
        return self._door.angle_deg

    @property
    def lock_state(self) -> LockState:
        return self._lock_state

    @property
    def occupant(self) -> NPC | None:
        return self._occupant

    @property
    def door_rect(self) -> tuple[int, int, int, int]:
        return self._door_rect

    @property
    def interaction_point(self) -> Point:
        return self._interaction_point

    @property
    def inside_interaction_point(self) -> Point | None:
        return self._inside_interaction_point

    @property
    def interior_rect(self) -> tuple[int, int, int, int] | None:
        return self._interior_rect

    @property
    def interaction_radius(self) -> float:
        return self._interaction_radius

    @property
    def toilet_rect(self) -> tuple[int, int, int, int] | None:
        return self._toilet_rect

    @property
    def inward_direction(self) -> Point:
        """The way the door swings open, into the stall."""
        return self._inward_direction

    @property
    def queue_line(self) -> QueueLine | None:
        """R1d-2: where people wait for this stall (None: no NPCs here)."""
        return self._queue_line

    @property
    def npc_use_point(self) -> Point | None:
        return self._npc_use_point

    def knock(self) -> InteractionResult:
        if self._occupant is None:
            return self._result(ResultCode.KNOCK_EMPTY, "敲了敲空隔間。")
        reaction = self._occupant.on_knock()
        return self._result(
            ResultCode.KNOCK_OCCUPIED,
            reaction.message,
            npc_reaction=reaction,
        )

    def pull_door(self) -> InteractionResult:
        if self._lock_state is LockState.LOCKED:
            return self._result(
                ResultCode.DOOR_LOCKED,
                "門已上鎖，無法拉開。",
                success=False,
            )
        if not self._door.request_open():
            return self._result(ResultCode.ALREADY_OPEN, "門已經開啟。")
        reaction = (
            self._occupant.on_door_opened()
            if self._occupant is not None
            else None
        )
        return self._result(
            ResultCode.DOOR_OPENED,
            "門已拉開。",
            state_changed=True,
            npc_reaction=reaction,
        )

    def push_door(self) -> InteractionResult:
        """Someone walks into the door from the aisle and pushes it.

        An unlocked door swings open, whoever is inside or not; the
        occupant, if any, reacts as when the door is pulled. A locked door,
        or one of a stall out of order, does not move.
        """
        if self._availability is Availability.OUT_OF_ORDER:
            return self._result(
                ResultCode.STALL_UNAVAILABLE,
                "隔間故障中。",
                success=False,
            )
        return self.pull_door()

    def open_door(self) -> InteractionResult:
        """Open the door as its own user does, going in or out.

        Unlike pull_door this is not someone barging in, so the occupant does
        not react.
        """
        if self._lock_state is LockState.LOCKED:
            return self._result(
                ResultCode.DOOR_LOCKED,
                "門已上鎖，無法打開。",
                success=False,
            )
        if not self._door.request_open():
            return self._result(ResultCode.ALREADY_OPEN, "門已經開啟。")
        return self._result(ResultCode.DOOR_OPENED, "門已打開。", True)

    def close_door(self) -> InteractionResult:
        if self._availability is Availability.CLEANING:
            return self._result(
                ResultCode.STALL_UNAVAILABLE,
                "清潔中的門必須保持開啟。",
                success=False,
            )
        if not self._door.request_close():
            return self._result(ResultCode.ALREADY_CLOSED, "門已經關閉。")
        return self._result(ResultCode.DOOR_CLOSED, "門開始自動關閉。", True)

    def update_door(
        self,
        dt: float,
        *,
        blocked: bool = False,
        hold_open: bool = False,
        obstacles: Iterable[Sequence[float]] = (),
    ) -> None:
        if self._availability is Availability.CLEANING:
            # A stall being cleaned keeps its door fully open, whatever is
            # around it, until the cleaning state ends.
            if self._door.motion_state is not DoorMotionState.OPEN:
                self._door.snap_open()
            return
        self._door.update(
            dt,
            blocked=blocked,
            hold_open=hold_open,
            obstacles=obstacles,
        )

    def lock_door(self) -> InteractionResult:
        if not self._door.is_fully_closed:
            return self._result(
                ResultCode.DOOR_MUST_BE_CLOSED,
                "必須先關門才能上鎖。",
                success=False,
            )
        if self._lock_state is LockState.LOCKED:
            return self._result(ResultCode.ALREADY_LOCKED, "門已經上鎖。")
        self._lock_state = LockState.LOCKED
        return self._result(
            ResultCode.DOOR_LOCKED_SUCCESSFULLY,
            "門已上鎖。",
            True,
        )

    def unlock_door(self) -> InteractionResult:
        if self._lock_state is LockState.UNLOCKED:
            return self._result(ResultCode.ALREADY_UNLOCKED, "門沒有上鎖。")
        self._lock_state = LockState.UNLOCKED
        return self._result(ResultCode.DOOR_UNLOCKED, "門已解鎖。", True)

    def set_occupant(self, occupant: NPC | None) -> InteractionResult:
        if occupant is None:
            return self._result(
                ResultCode.OCCUPANT_REQUIRED,
                "必須指定 NPC 才能安排入住。",
                success=False,
            )
        if self._availability is not Availability.AVAILABLE:
            return self._result(
                ResultCode.STALL_UNAVAILABLE,
                "隔間目前不可使用。",
                success=False,
            )
        if self._occupant is not None:
            if self._occupant is occupant and occupant.current_stall is self:
                return self._result(
                    ResultCode.NPC_ALREADY_IN_STALL,
                    "NPC 已在此隔間內。",
                )
            return self._result(
                ResultCode.STALL_OCCUPIED,
                "隔間已有占用者。",
                success=False,
            )
        if occupant.current_stall is not None:
            return self._result(
                ResultCode.NPC_ALREADY_IN_STALL,
                "NPC 已在其他隔間內。",
                success=False,
            )

        occupant._set_current_stall(self)
        self._occupant = occupant
        return self._result(ResultCode.OCCUPANT_SET, "隔間內有人。", True)

    def clear_occupant(self, occupant: NPC) -> InteractionResult:
        if (
            self._occupant is not occupant
            or occupant.current_stall is not self
        ):
            return self._result(
                ResultCode.OCCUPANT_MISMATCH,
                "指定的 NPC 並非此隔間的占用者。",
                success=False,
            )

        occupant._set_current_stall(None)
        self._occupant = None
        return self._result(ResultCode.OCCUPANT_CLEARED, "隔間內已無人。", True)

    def set_availability(self, availability: Availability) -> InteractionResult:
        if self._availability is availability:
            return self._result(ResultCode.ALREADY_AVAILABLE, "隔間狀態沒有改變。")
        self._availability = availability
        if availability is Availability.CLEANING:
            self._door.snap_open()
        return self._result(
            ResultCode.AVAILABILITY_CHANGED,
            "隔間可用狀態已更新。",
            True,
        )

    def can_use(self) -> bool:
        return (
            self._availability is Availability.AVAILABLE
            and self._occupant is None
            and self._lock_state is LockState.UNLOCKED
        )

    def is_inside(self, position: Point) -> bool:
        """Whether ``position`` lies within this stall, behind its door."""
        if self._interior_rect is None:
            return False
        x, y, width, height = self._interior_rect
        return x <= position[0] < x + width and y <= position[1] < y + height

    def interaction_distance(self, position: Point) -> float | None:
        """Distance to the interaction point that applies at ``position``.

        Inside this stall, the inside point applies. On the aisle side of the
        door line, the outside point applies. Anywhere else on the inner side
        (for example inside a neighbouring stall) there is no interaction.
        Returns ``None`` when ``position`` is out of range.
        """
        if self.is_inside(position):
            point = self._inside_interaction_point
        elif self._is_on_aisle_side(position):
            point = self._interaction_point
        else:
            point = None
        if point is None:
            return None
        distance = hypot(position[0] - point[0], position[1] - point[1])
        return distance if distance <= self._interaction_radius else None

    def is_near_toilet(self, position: Point) -> bool:
        if self._toilet_rect is None:
            return False
        x, y, width, height = self._toilet_rect
        nearest_x = min(max(position[0], x), x + width)
        nearest_y = min(max(position[1], y), y + height)
        return hypot(
            position[0] - nearest_x,
            position[1] - nearest_y,
        ) <= self.TOILET_REACH

    def check_player_use(self, position: Point) -> InteractionResult:
        """Whether a player standing at ``position`` may use this toilet.

        All of these must hold: inside this stall, stall available, no one
        else inside, next to the toilet, door fully closed, door locked.
        The first unmet condition is reported. Nothing is changed.
        """
        if not self.is_inside(position):
            return self._result(
                ResultCode.NOT_INSIDE_STALL,
                "必須在隔間內才能使用。",
                success=False,
            )
        if self._availability is not Availability.AVAILABLE:
            return self._result(
                ResultCode.STALL_UNAVAILABLE,
                "隔間目前不可使用。",
                success=False,
            )
        if self._occupant is not None:
            return self._result(
                ResultCode.STALL_OCCUPIED,
                "隔間已有占用者。",
                success=False,
            )
        if not self.is_near_toilet(position):
            return self._result(
                ResultCode.TOO_FAR_FROM_TOILET,
                "離馬桶太遠。",
                success=False,
            )
        if not self._door.is_fully_closed:
            return self._result(
                ResultCode.DOOR_MUST_BE_CLOSED,
                "必須先關門。",
                success=False,
            )
        if self._lock_state is not LockState.LOCKED:
            return self._result(
                ResultCode.DOOR_MUST_BE_LOCKED,
                "必須先鎖門。",
                success=False,
            )
        return self._result(ResultCode.PLAYER_CAN_USE, "可以使用。")

    def is_near_interaction_point(self, position: Point) -> bool:
        return self.interaction_distance(position) is not None

    def _is_on_aisle_side(self, position: Point) -> bool:
        if self._interior_rect is None:
            return True
        hinge_x, hinge_y = self._door.hinge
        inward_x, inward_y = self._inward_direction
        return (
            (position[0] - hinge_x) * inward_x
            + (position[1] - hinge_y) * inward_y
        ) < 0

    def _result(
        self,
        result_code: ResultCode,
        message: str,
        state_changed: bool = False,
        *,
        success: bool = True,
        npc_reaction: NPCReaction | None = None,
    ) -> InteractionResult:
        return InteractionResult(
            success,
            result_code,
            message,
            state_changed,
            npc_reaction,
        )
