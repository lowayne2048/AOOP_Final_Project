from __future__ import annotations

from collections.abc import Iterable, Mapping
from types import MappingProxyType
from typing import TYPE_CHECKING

from gender import Gender
from map_data import MapData, Point, StallConfig
from stall import InteractionResult, ResultCode, Stall

if TYPE_CHECKING:
    from npc import NPC


class StallManager:
    def __init__(
        self,
        restroom_id: str,
        configs: Iterable[StallConfig],
        *,
        gender: Gender | None = None,
        any_restroom: bool = False,
    ) -> None:
        """M1b, ``any_restroom``: the stalls of every restroom on a floor of
        the big map, ``restroom_id`` naming the floor instead."""
        self._restroom_id = restroom_id
        # Only NPCs of this gender may enter; None places no restriction.
        self._gender = gender
        self._stalls: dict[str, Stall] = {}
        for config in configs:
            if config.restroom_id != restroom_id and not any_restroom:
                raise ValueError(
                    f"Stall {config.stall_id!r} belongs to {config.restroom_id!r}, "
                    f"not {restroom_id!r}"
                )
            if config.stall_id in self._stalls:
                raise ValueError(f"Duplicate stall ID: {config.stall_id}")
            self._stalls[config.stall_id] = Stall(config)
        self._stall_view = MappingProxyType(self._stalls)

    @property
    def restroom_id(self) -> str:
        return self._restroom_id

    @property
    def gender(self) -> Gender | None:
        return self._gender

    @property
    def stalls(self) -> Mapping[str, Stall]:
        return self._stall_view

    @classmethod
    def from_map_data(cls, map_data: MapData) -> StallManager:
        if not map_data.stalls:
            raise ValueError(f"Map {map_data.name!r} has no stall configuration")
        restroom_ids = {config.restroom_id for config in map_data.stalls}
        if len(restroom_ids) != 1:
            raise ValueError("A restroom map must contain stalls for exactly one restroom")
        return cls(restroom_ids.pop(), map_data.stalls, gender=map_data.gender)

    def only(self, restroom_id: str, gender: Gender | None) -> StallManager:
        """M4-1: the stalls of one of the restrooms on this floor (the very
        same stalls), for that restroom's NPCs."""
        part = StallManager(restroom_id, (), gender=gender)
        part._stalls.update(
            (stall_id, stall)
            for stall_id, stall in self._stalls.items()
            if stall.restroom_id == restroom_id
        )
        return part

    def get_stall(self, stall_id: str) -> Stall:
        try:
            return self._stalls[stall_id]
        except KeyError:
            raise KeyError(f"Unknown stall ID {stall_id!r} in {self.restroom_id!r}") from None

    def enter_stall(self, npc: NPC | None, stall: Stall) -> InteractionResult:
        if self._stalls.get(stall.stall_id) is not stall:
            return InteractionResult(
                False,
                ResultCode.STALL_NOT_MANAGED,
                "此隔間不屬於目前的廁所。",
                False,
            )
        if npc is not None and self._gender is not None and npc.gender != self._gender:
            return InteractionResult(
                False,
                ResultCode.WRONG_RESTROOM,
                "這間廁所不是給這個性別使用的。",
                False,
            )
        return stall.set_occupant(npc)

    def leave_stall(self, npc: NPC, stall: Stall) -> InteractionResult:
        if self._stalls.get(stall.stall_id) is not stall:
            return InteractionResult(
                False,
                ResultCode.STALL_NOT_MANAGED,
                "此隔間不屬於目前的廁所。",
                False,
            )
        return stall.clear_occupant(npc)

    def nearby_stalls(self, position: Point) -> list[Stall]:
        nearby = []
        for stall in self._stalls.values():
            distance = stall.interaction_distance(position)
            if distance is not None:
                nearby.append((distance, stall.stall_id, stall))
        nearby.sort(key=lambda entry: (entry[0], entry[1]))
        return [stall for _, _, stall in nearby]

    def stall_containing(self, position: Point) -> Stall | None:
        for stall in self._stalls.values():
            if stall.is_inside(position):
                return stall
        return None

    def nearest_stall(self, position: Point) -> Stall | None:
        nearby = self.nearby_stalls(position)
        return nearby[0] if nearby else None
