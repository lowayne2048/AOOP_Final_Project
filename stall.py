from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from math import hypot
from typing import TYPE_CHECKING

from map_data import Point, StallConfig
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
    NPC_ALREADY_IN_STALL = auto()
    OCCUPANT_REQUIRED = auto()
    OCCUPANT_MISMATCH = auto()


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
                else 0.0
            ),
        )
        self._interaction_point = config.interaction_point
        self._interaction_radius = config.interaction_radius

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
    def interaction_radius(self) -> float:
        return self._interaction_radius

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

    def close_door(self) -> InteractionResult:
        if not self._door.request_close():
            return self._result(ResultCode.ALREADY_CLOSED, "門已經關閉。")
        return self._result(ResultCode.DOOR_CLOSED, "門開始自動關閉。", True)

    def update_door(self, dt: float, *, blocked: bool = False) -> None:
        self._door.update(dt, blocked=blocked)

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

    def is_near_interaction_point(self, position: Point) -> bool:
        return hypot(
            position[0] - self._interaction_point[0],
            position[1] - self._interaction_point[1],
        ) <= self._interaction_radius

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
