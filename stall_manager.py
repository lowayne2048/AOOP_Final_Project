from __future__ import annotations

from collections.abc import Iterable

from map_data import MapData, Point, StallConfig
from stall import Stall


class StallManager:
    def __init__(self, restroom_id: str, configs: Iterable[StallConfig]) -> None:
        self.restroom_id = restroom_id
        self.stalls: dict[str, Stall] = {}
        for config in configs:
            if config.restroom_id != restroom_id:
                raise ValueError(
                    f"Stall {config.stall_id!r} belongs to {config.restroom_id!r}, "
                    f"not {restroom_id!r}"
                )
            if config.stall_id in self.stalls:
                raise ValueError(f"Duplicate stall ID: {config.stall_id}")
            self.stalls[config.stall_id] = Stall(config)

    @classmethod
    def from_map_data(cls, map_data: MapData) -> StallManager:
        if not map_data.stalls:
            raise ValueError(f"Map {map_data.name!r} has no stall configuration")
        restroom_ids = {config.restroom_id for config in map_data.stalls}
        if len(restroom_ids) != 1:
            raise ValueError("A restroom map must contain stalls for exactly one restroom")
        return cls(restroom_ids.pop(), map_data.stalls)

    def get_stall(self, stall_id: str) -> Stall:
        try:
            return self.stalls[stall_id]
        except KeyError:
            raise KeyError(f"Unknown stall ID {stall_id!r} in {self.restroom_id!r}") from None

    def nearby_stalls(self, position: Point) -> list[Stall]:
        nearby = (
            stall
            for stall in self.stalls.values()
            if stall.is_near_interaction_point(position)
        )
        return sorted(
            nearby,
            key=lambda stall: (
                (position[0] - stall.interaction_point[0]) ** 2
                + (position[1] - stall.interaction_point[1]) ** 2
            ),
        )
