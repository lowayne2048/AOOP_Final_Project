from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from random import Random
from typing import TYPE_CHECKING

from stall import EventCode, NPCReaction, NPCReactionCode

if TYPE_CHECKING:
    from npc import NPC


BehaviorContext = Mapping[str, object]


class NPCBehavior(ABC):
    overrides_personality = False
    # How long (seconds) an NPC doing this stays in the stall.
    DURATION_RANGE_S: tuple[float, float] = (15.0, 45.0)

    def get_duration(self, npc: NPC, rng: Random) -> float:
        low, high = self.DURATION_RANGE_S
        return rng.uniform(low, high)

    @abstractmethod
    def can_start(
        self,
        npc: NPC,
        context: BehaviorContext | None = None,
    ) -> bool:
        raise NotImplementedError

    def on_start(self, npc: NPC) -> None:
        pass

    def update(self, npc: NPC, dt: float) -> None:
        pass

    @abstractmethod
    def on_knock(self, npc: NPC) -> NPCReaction:
        raise NotImplementedError

    @abstractmethod
    def on_door_opened(self, npc: NPC) -> NPCReaction:
        raise NotImplementedError

    def on_end(self, npc: NPC) -> None:
        pass

    @property
    def visible_clues(self) -> tuple[EventCode, ...]:
        return ()


class NormalUseBehavior(NPCBehavior):
    def can_start(
        self,
        npc: NPC,
        context: BehaviorContext | None = None,
    ) -> bool:
        return True

    def on_knock(self, npc: NPC) -> NPCReaction:
        return NPCReaction(NPCReactionCode.ACKNOWLEDGED, "請稍等。")

    def on_door_opened(self, npc: NPC) -> NPCReaction:
        return NPCReaction(NPCReactionCode.DISTURBED, "請先把門關上。")


class SmokingBehavior(NPCBehavior):
    overrides_personality = True
    DURATION_RANGE_S = (60.0, 120.0)

    def can_start(
        self,
        npc: NPC,
        context: BehaviorContext | None = None,
    ) -> bool:
        return (
            npc.has_trait("smoker")
            and context is not None
            and context.get("smoking_allowed") is True
        )

    def on_knock(self, npc: NPC) -> NPCReaction:
        return NPCReaction(
            NPCReactionCode.STARTLED,
            "誰在敲門？",
            self.visible_clues,
        )

    def on_door_opened(self, npc: NPC) -> NPCReaction:
        return NPCReaction(
            NPCReactionCode.DISTURBED,
            "突然開門了！",
            self.visible_clues,
        )

    @property
    def visible_clues(self) -> tuple[EventCode, ...]:
        return (EventCode.SMOKE,)


class EatingBehavior(NPCBehavior):
    overrides_personality = True
    DURATION_RANGE_S = (90.0, 150.0)

    def can_start(
        self,
        npc: NPC,
        context: BehaviorContext | None = None,
    ) -> bool:
        return (
            npc.has_trait("eats_in_restroom")
            and context is not None
            and context.get("eating_allowed") is True
        )

    def on_knock(self, npc: NPC) -> NPCReaction:
        return NPCReaction(
            NPCReactionCode.ACKNOWLEDGED,
            "等一下，我正在吃東西。",
            self.visible_clues,
        )

    def on_door_opened(self, npc: NPC) -> NPCReaction:
        return NPCReaction(
            NPCReactionCode.DISTURBED,
            "請不要突然開門。",
            self.visible_clues,
        )

    @property
    def visible_clues(self) -> tuple[EventCode, ...]:
        return (EventCode.EATING,)


Behavior = NPCBehavior
QuietBehavior = NormalUseBehavior
