"""G4-5a (the user): E by the toilet no longer ends it at once: the player
has to get it out. Each push (E or the left mouse button) counts; as many
pushes are needed as PUSHES_PER_PERCENT of the urgency there was at the
start (the more urgent, the longer), and at most one every PUSH_GAP_S is
counted (no faster than 10 a second: no machine doing it). The urgency
goes down as far along as the pushes are (half the pushes, half of it
left; lasting and a while's alike). Sitting, the urgency grows no more
and the player does not move; W, A, S or D stand them up (what is out
stays out). Only the door shut is needed, not locked (the user: quicker,
but someone may push it open). Only reads the time it is given: no random
draws.
"""

from __future__ import annotations

from math import ceil, inf

PUSHES_PER_PERCENT = 1.0
PUSH_GAP_S = 0.1
SIT_DROP_PX = 22.5  # the eyes this much lower sitting (0.45 m; FloorScene.fp_camera)
EPSILON = 1e-9
MIN_PUSHES = 30  # G4-11 (the user): 1-30% of true urgency all take 30


class Defecation:
    """One sitting in ``stall``, from ``urgency`` as it is now."""

    def __init__(self, stall, urgency, felt=None) -> None:
        self.stall = stall
        self.lasting, self.a_while = urgency.base_urgency, urgency.temporary_urgency
        # G4-6: the felt urgency (FeltUrgency) goes down alike
        self.felt = felt
        self.felt_start = 0.0 if felt is None else felt.value
        self.start = urgency.total_urgency
        # G4-11 (the user): MIN_PUSHES at the least (early, the true one low)
        self.needed = max(MIN_PUSHES, ceil(self.start * PUSHES_PER_PERCENT - EPSILON))
        self.pushes = 0
        self._last_s = -inf

    @property
    def left(self) -> float:
        """How much of it is still in (1 at the start, 0 out)."""
        return max(0.0, 1.0 - self.pushes / self.needed)

    @property
    def done(self) -> bool:
        return self.pushes >= self.needed

    def push(self, now_s: float, urgency) -> bool:
        """A push at ``now_s`` (the game's time): whether it counted; the
        urgency goes down with it."""
        if self.done or now_s - self._last_s < PUSH_GAP_S - EPSILON:
            return False
        self._last_s = now_s
        self.pushes += 1
        urgency.base_urgency = self.lasting * self.left
        urgency.temporary_urgency = self.a_while * self.left
        if self.felt is not None:
            self.felt.relieve_to(self.felt_start * self.left, self.left)
        return True
