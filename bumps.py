"""The player walking into NPCs (07C-3; RF-4b: from SceneManager).

Only a new bump counts: pushing on against someone does nothing more, and an
NPC that has just said something lets the player bump it again for a while
(BUMP_COOLDOWN_S) before saying anything more. What a bump costs (urgency,
reeling for BUMP_STAGGER_S) is SceneManager's; ``Bumps`` only says who
reacts.
"""

from __future__ import annotations

from collections.abc import Sequence

from npc import NPC

# After saying something about being walked into, an NPC lets the player
# bump it again this long before it says anything more.
BUMP_COOLDOWN_S = 1.5
# How long the player reels after walking into an NPC.
BUMP_STAGGER_S = 0.3


class Bumps:
    """Who the player is walking into, and who has spoken lately."""

    def __init__(self) -> None:
        self._bumping: set[NPC] = set()
        self._cooldowns: dict[NPC, float] = {}

    def clear(self) -> None:
        """Nobody bumped (a new attempt)."""
        self._bumping = set()
        self._cooldowns = {}

    def react(self, npcs: Sequence[NPC]) -> list[NPC]:
        """The player is walking into ``npcs`` this frame: those who react
        (a new bump, not cooling down), in order."""
        reacting = []
        for npc in npcs:
            if npc in self._bumping or self._cooldowns.get(npc, 0.0) > 0:
                continue
            reacting.append(npc)
            self._cooldowns[npc] = BUMP_COOLDOWN_S
        self._bumping = set(npcs)
        return reacting

    def cool_down(self, dt: float) -> None:
        for npc in list(self._cooldowns):
            self._cooldowns[npc] -= max(0.0, dt)
            if self._cooldowns[npc] <= 0:
                del self._cooldowns[npc]
