"""The player walking into NPCs (07C-3; RF-4b: from SceneManager).

Only a new bump counts: pushing on against someone does nothing more, and an
NPC that has just said something lets the player bump it again for a while
(BUMP_COOLDOWN_S) before saying anything more. What a bump costs (urgency,
B8: pushed back, KNOCK_BACK_*) is SceneManager's; ``Bumps`` only says who
reacts.
"""

from __future__ import annotations

from collections.abc import Sequence

from npc import NPC

# After saying something about being walked into, an NPC lets the player
# bump it again this long before it says anything more.
BUMP_COOLDOWN_S = 1.5
# B8 (the user; was 0.3 s of reeling, 07C-3): walking into someone or
# something (a wall, a desk, a tree: GameMap.wall_hit), the player is
# pushed back this far (m) and the keys do not move them this long (s);
# every time, the cool-downs only keep the urgency and the words from
# coming again.
KNOCK_BACK_WALKING = (0.20, 0.5)
KNOCK_BACK_RUNNING = (0.40, 1.0)
# M1c-7b: after walking into a wall, the next one counts only this long
# after the player was last against one (pushing on never counts again).
WALL_COOLDOWN_S = 1.0


class Bumps:
    """Who the player is walking into, and who has spoken lately."""

    def __init__(self) -> None:
        self._bumping: set[NPC] = set()
        self._cooldowns: dict[NPC, float] = {}
        self._against_wall = False
        self._wall_cooldown = 0.0

    def clear(self) -> None:
        """Nobody bumped (a new attempt)."""
        self._bumping = set()
        self._cooldowns = {}
        self._against_wall = False
        self._wall_cooldown = 0.0

    def hit_wall(self, hitting: bool) -> bool:
        """M1c-7b: the player is (``hitting``) or is not walking into a wall
        this frame: whether that counts: a new hit (pushing on against it
        never counts again, however long a frame), not within
        WALL_COOLDOWN_S of last being against one."""
        counts = hitting and not self._against_wall and self._wall_cooldown <= 0
        if hitting:
            self._wall_cooldown = WALL_COOLDOWN_S
        self._against_wall = hitting
        return counts

    def new_wall_contact(self, hitting: bool) -> bool:
        """B8: whether the player has just walked into a wall (``hitting``
        this frame, not the frame before), cool-down or not. Ask before
        ``hit_wall``."""
        return hitting and not self._against_wall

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
        self._wall_cooldown = max(0.0, self._wall_cooldown - max(0.0, dt))
        for npc in list(self._cooldowns):
            self._cooldowns[npc] -= max(0.0, dt)
            if self._cooldowns[npc] <= 0:
                del self._cooldowns[npc]
