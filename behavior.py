from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping
from random import Random
from typing import TYPE_CHECKING

from stall import NPCReaction, NPCReactionCode

if TYPE_CHECKING:
    from npc import NPC


BehaviorContext = Mapping[str, object]


class NPCBehavior(ABC):
    overrides_personality = False
    # How long (seconds) an NPC doing this stays in the stall.
    DURATION_RANGE_S: tuple[float, float] = (12.0, 35.0)  # (G4-10: was 15-45; G4-11: 10-25 too easy)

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


class LongUseBehavior(NPCBehavior):
    """B3-3 (the user): in the stall a long while (smoking, eating, on the
    phone: from outside nobody can tell which, so one kind). Its knock and
    door lines are the NPC's own (personality)."""

    DURATION_RANGE_S = (45.0, 90.0)  # (G4-10: was 60-150; G4-11: 30-60 too easy)

    def can_start(
        self,
        npc: NPC,
        context: BehaviorContext | None = None,
    ) -> bool:
        return npc.has_trait("long_use") and context is not None and context.get("long_use_allowed") is True

    def on_knock(self, npc: NPC) -> NPCReaction:
        return NPCReaction(NPCReactionCode.ACKNOWLEDGED, "有人。")

    def on_door_opened(self, npc: NPC) -> NPCReaction:
        return NPCReaction(NPCReactionCode.DISTURBED, "請不要突然開門。")


Behavior = NPCBehavior
QuietBehavior = NormalUseBehavior
