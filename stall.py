from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto
from math import hypot
from typing import TYPE_CHECKING

from map_data import Point, StallConfig

if TYPE_CHECKING:
    from npc import NPC


class Availability(Enum):
    AVAILABLE = auto()
    OUT_OF_ORDER = auto()
    CLEANING = auto()


class DoorState(Enum):
    OPEN = auto()
    CLOSED = auto()


class LockState(Enum):
    LOCKED = auto()
    UNLOCKED = auto()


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


@dataclass(frozen=True)
class InteractionResult:
    success: bool
    result_code: ResultCode
    message: str
    state_changed: bool


class Stall:
    def __init__(
        self,
        config: StallConfig,
        *,
        availability: Availability = Availability.AVAILABLE,
        door_state: DoorState = DoorState.CLOSED,
        lock_state: LockState = LockState.UNLOCKED,
        occupant: NPC | None = None,
    ) -> None:
        self._stall_id = config.stall_id
        self._restroom_id = config.restroom_id
        self._availability = availability
        self._door_state = door_state
        self._lock_state = lock_state
        self._occupant = occupant
        self._door_rect = config.door_rect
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
        return self._door_state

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
        return self._result(ResultCode.KNOCK_OCCUPIED, "隔間內有人。")

    def pull_door(self) -> InteractionResult:
        if self._door_state is DoorState.OPEN:
            return self._result(ResultCode.ALREADY_OPEN, "門已經開啟。")
        if self._lock_state is LockState.LOCKED:
            return self._result(ResultCode.DOOR_LOCKED, "門已上鎖，無法拉開。", False)
        self._door_state = DoorState.OPEN
        return self._result(ResultCode.DOOR_OPENED, "門已拉開。", True)

    def close_door(self) -> InteractionResult:
        if self._door_state is DoorState.CLOSED:
            return self._result(ResultCode.ALREADY_CLOSED, "門已經關閉。")
        self._door_state = DoorState.CLOSED
        return self._result(ResultCode.DOOR_CLOSED, "門已關閉。", True)

    def lock_door(self) -> InteractionResult:
        if self._door_state is not DoorState.CLOSED:
            return self._result(
                ResultCode.DOOR_MUST_BE_CLOSED,
                "必須先關門才能上鎖。",
                False,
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

    def set_occupant(self, occupant: NPC) -> InteractionResult:
        self._occupant = occupant
        return self._result(ResultCode.OCCUPANT_SET, "隔間內有人。", True)

    def clear_occupant(self) -> InteractionResult:
        if self._occupant is None:
            return self._result(ResultCode.KNOCK_EMPTY, "隔間目前沒有人。")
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
    ) -> InteractionResult:
        success = result_code not in {
            ResultCode.DOOR_LOCKED,
            ResultCode.DOOR_MUST_BE_CLOSED,
            ResultCode.STALL_UNAVAILABLE,
            ResultCode.STALL_OCCUPIED,
            ResultCode.STALL_IN_USE,
        }
        return InteractionResult(success, result_code, message, state_changed)
