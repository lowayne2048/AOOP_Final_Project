from __future__ import annotations

from collections.abc import Callable, Iterable
from random import Random
from typing import TYPE_CHECKING

from typing import ClassVar

import pygame

from behavior import (
    BehaviorContext,
    LongUseBehavior,
    NPCBehavior,
    NormalUseBehavior,
)
from body_shape import Body, body_size, faces_across, yaw_of
from gender import Gender
from stall import NPCReaction, NPCReactionCode

if TYPE_CHECKING:
    from stall import Stall


# M5-3c: how many times anyone has gone somewhere else or been put somewhere
# (collision.Bodies looks people up by place and square, and looks again
# once this has changed).
LOCATION_CHANGES = 0

# B3-3 (the user): said to a knock by anyone in a stall, besides their own line.
KNOCK_LINES = ("在努力了……", "急什麼？", "不要催。")


class NPC:
    """Base of every NPC. Not created directly: an NPC always has a gender,
    so build a MaleNPC / FemaleNPC or one of their personality subclasses."""

    GENDER: ClassVar[Gender | None] = None
    DEFAULT_TRAITS: frozenset[str] = frozenset()
    PERSONALITY_REACTIONS: dict[str, NPCReaction] = {}
    KNOCK_PATIENCE_COST = 5.0
    # Special behaviors this kind of NPC may pick, with their chance. Each
    # still has to pass the behavior's own can_start (traits and context).
    SPECIAL_BEHAVIORS: tuple[tuple[type[NPCBehavior], float], ...] = ()
    # Chance of locking the stall door after going in.
    LOCK_CHANCE = 0.8
    # Chance of cutting in to the front of a stall queue when joining it.
    CUT_IN_CHANCE = 0.05
    # Said when the player has stood in this NPC's way for a while.
    EXCUSE_LINE = "借過一下。"
    # R1d-3c-2e: to the player who did not move up in line, before taking
    # their place.
    MOVE_UP_LINE = "你沒有要排隊的話我就往前嘍？"
    # 07C-3: said when the player walks into this NPC.
    BUMP_LINE = "不好意思。"
    # P2-5: said, first in line, to the player cutting in ahead, while
    # shoving them aside (roughly: farther, and it costs them urgency).
    NO_CUTTING_LINE = "排隊啦，後面排。"
    SHOVES_HARD = False
    # Body size in pixels, the same as the player's: a square, unless given
    # a person's body (``set_body``, R1d-3a, the layout prototypes only).
    SIZE = 24
    DEFAULT_WALK_SPEED = 170.0
    # R1d-3b: how fast people really walk (m/s), each NPC a little
    # different. The layout prototypes scale it to the game's sped-up time
    # (``walk_speed_range``); the real game still goes by its floor settings.
    WALK_SPEED_M_S: ClassVar[tuple[float, float]] = (1.2, 1.6)

    def __init__(
        self,
        npc_id: str,
        name: str,
        *,
        patience: float = 100.0,
        behavior: NPCBehavior | None = None,
        behavior_context: BehaviorContext | None = None,
        traits: Iterable[str] = (),
        walk_speed: float = DEFAULT_WALK_SPEED,
    ) -> None:
        if self.GENDER is None:
            raise TypeError(
                f"{type(self).__name__} has no gender; use a MaleNPC or FemaleNPC subclass"
            )
        if not npc_id:
            raise ValueError("npc_id must not be empty")
        if patience < 0:
            raise ValueError("patience must not be negative")
        if walk_speed <= 0:
            raise ValueError("walk_speed must be positive")

        self._npc_id = npc_id
        self._name = name
        self._patience = patience
        self._knocks = 0  # B3-3: which of the knock lines (its own numbers)
        # B8: its stall door was pushed open on it (RestroomTraffic locks it
        # again, once shut, if it had not locked it).
        self.door_pushed_open = False
        self._traits = frozenset(traits) | self.DEFAULT_TRAITS
        self._current_stall: Stall | None = None
        self._remaining_use_s: float | None = None
        self._walk_speed = float(walk_speed)
        # Where the NPC is: "hallway", a restroom id, or None when it is not
        # in the world. ``position`` is the centre of its body there.
        self._location: str | None = None
        self.position = pygame.Vector2()
        # R1d-3a: a body the shape of a person (across the shoulders, front
        # to back, px) lying along the axis the NPC last walked, or None for
        # the plain SIZE square.
        self.body: Body | None = None
        self._facing_across = False  # walking left or right on the map
        self._current_behavior = NormalUseBehavior()
        initial_behavior = (
            behavior if behavior is not None else NormalUseBehavior()
        )
        if not initial_behavior.can_start(self, behavior_context):
            raise ValueError(
                f"{type(initial_behavior).__name__} cannot start for NPC {npc_id!r}"
            )
        self._current_behavior = initial_behavior
        # M4-4: the one of the player's classmates this is, on their way
        # (M5-2a: the pupil of any class, class_roster).
        self.looks_like: NPC | None = None
        initial_behavior.on_start(self)

    @property
    def npc_id(self) -> str:
        return self._npc_id

    @property
    def name(self) -> str:
        return self._name

    @property
    def gender(self) -> Gender:
        assert self.GENDER is not None
        return self.GENDER

    @property
    def patience(self) -> float:
        return self._patience

    @property
    def traits(self) -> frozenset[str]:
        return self._traits

    @property
    def walk_speed(self) -> float:
        return self._walk_speed

    @classmethod
    def walk_speed_range(cls, px_s_per_m_s: float) -> tuple[float, float]:
        """This kind of NPC's walking speeds in px/s, ``px_s_per_m_s`` px/s
        for every real m/s (scale and the game's time together)."""
        low, high = cls.WALK_SPEED_M_S
        return (low * px_s_per_m_s, high * px_s_per_m_s)

    @property
    def location(self) -> str | None:
        return self._location

    @location.setter
    def location(self, location: str | None) -> None:
        global LOCATION_CHANGES
        if location != self._location:
            self._location = location
            LOCATION_CHANGES += 1

    @property
    def rect(self) -> pygame.Rect:
        if self.body is None:
            rect = pygame.Rect(0, 0, self.SIZE, self.SIZE)
        else:
            rect = pygame.Rect((0, 0), body_size(self.body, self._facing_across))
        rect.center = (round(self.position.x), round(self.position.y))
        return rect

    @property
    def lies_across(self) -> bool:
        """Whether its body lies across the map (walking left or right)."""
        return self._facing_across

    def set_body(self, body: Body | None) -> None:
        """Take a person-shaped body (across, front to back), or the plain
        square again (None); the centre stays where it is."""
        self.body = body

    def body_size_facing(self, heading: tuple[float, float]) -> tuple[int, int]:
        """Width and height of the body once turned to walk along
        ``heading`` (as it lies now for no heading)."""
        if self.body is None:
            return (self.SIZE, self.SIZE)
        if heading[0] == 0 and heading[1] == 0:
            return body_size(self.body, self._facing_across)
        return body_size(self.body, faces_across(yaw_of(*heading), None))

    def face(self, heading: tuple[float, float]) -> None:
        """Turn the body to face along ``heading`` straight away (someone
        placed where they stand, e.g. at a toilet facing the door)."""
        if heading[0] != 0 or heading[1] != 0:
            self._facing_across = faces_across(yaw_of(*heading), None)

    def turn_body(
        self,
        heading: tuple[float, float],
        fits: Callable[[pygame.Rect], bool],
    ) -> None:
        """Turn a person-shaped body to the axis of ``heading`` (the way it
        walks), about its centre, unless ``fits`` says the turned body would
        not fit there; then it turns later, once it does (as the player)."""
        if self.body is None or (heading[0] == 0 and heading[1] == 0):
            return
        across = faces_across(yaw_of(*heading), self._facing_across)
        if across == self._facing_across:
            return
        self._facing_across = across
        if not fits(self.rect):
            self._facing_across = not across

    def place(self, location: str, position: tuple[float, float]) -> None:
        global LOCATION_CHANGES
        if location == self._location:
            LOCATION_CHANGES += 1  # (put elsewhere at once, in the same place)
        self.location = location
        self.position.update(position)

    def walk_towards(self, target: tuple[float, float], distance: float) -> float:
        """Walk up to ``distance`` pixels straight at ``target``.

        Returns the distance left over after reaching it (0 if not reached).
        """
        to_target = pygame.Vector2(target) - self.position
        gap = to_target.length()
        if gap <= distance:
            self.position.update(target)
            return distance - gap
        self.position += to_target * (distance / gap)
        return 0.0

    @property
    def current_behavior(self) -> NPCBehavior:
        return self._current_behavior

    @property
    def behavior(self) -> NPCBehavior:
        return self._current_behavior

    @property
    def current_stall(self) -> Stall | None:
        return self._current_stall

    @property
    def remaining_use_s(self) -> float | None:
        """Seconds left in the stall, or None when no timed use is running."""
        return self._remaining_use_s

    @property
    def is_done_using(self) -> bool:
        return self._remaining_use_s is not None and self._remaining_use_s <= 0

    def choose_behavior(
        self,
        context: BehaviorContext | None,
        rng: Random,
    ) -> NPCBehavior:
        """Pick what this NPC does in the stall, from its own nature."""
        for behavior_type, chance in self.SPECIAL_BEHAVIORS:
            behavior = behavior_type()
            if behavior.can_start(self, context) and rng.random() < chance:
                return behavior
        return NormalUseBehavior()

    def decides_to_lock(self, rng: Random) -> bool:
        return rng.random() < self.LOCK_CHANCE

    def decides_to_cut_in(self, rng: Random) -> bool:
        return rng.random() < self.CUT_IN_CHANCE

    def begin_stall_use(self, duration_s: float) -> None:
        if duration_s < 0:
            raise ValueError("duration_s must not be negative")
        self._remaining_use_s = float(duration_s)

    def finish_stall_use(self) -> None:
        self._remaining_use_s = None

    def has_trait(self, trait: str) -> bool:
        return trait in self._traits

    def change_behavior(
        self,
        behavior: NPCBehavior,
        context: BehaviorContext | None = None,
    ) -> bool:
        if not behavior.can_start(self, context):
            return False
        if behavior is self._current_behavior:
            return True

        self._current_behavior.on_end(self)
        self._current_behavior = behavior
        behavior.on_start(self)
        return True

    def update_behavior(self, dt: float) -> None:
        self._current_behavior.update(self, dt)
        if self._remaining_use_s is not None and dt > 0:
            self._remaining_use_s = max(0.0, self._remaining_use_s - dt)

    def end_behavior(self) -> None:
        self._current_behavior.on_end(self)

    def on_knock(self) -> NPCReaction:
        self._patience = max(0.0, self._patience - self.KNOCK_PATIENCE_COST)
        reaction = self._apply_personality("knock", self._current_behavior.on_knock(self))
        # B3-3 (the user): whatever it does in there, it may say any of
        # these too (drawn from its own numbers, not the game's).
        self._knocks += 1
        lines = (reaction.message, *KNOCK_LINES)
        said = Random(f"knock {self.npc_id} {self._knocks}").choice(lines)
        return NPCReaction(reaction.result_code, said)

    def on_door_opened(self) -> NPCReaction:
        self.door_pushed_open = True
        reaction = self._current_behavior.on_door_opened(self)
        return self._apply_personality("door_opened", reaction)

    def _apply_personality(
        self,
        interaction: str,
        reaction: NPCReaction,
    ) -> NPCReaction:
        if self._current_behavior.overrides_personality:
            return reaction
        return self.PERSONALITY_REACTIONS.get(interaction, reaction)

    def _set_current_stall(self, stall: Stall | None) -> None:
        self._current_stall = stall


class MaleNPC(NPC):
    """A male student with no particular personality."""

    GENDER = Gender.MALE


class FemaleNPC(NPC):
    """A female student with no particular personality."""

    GENDER = Gender.FEMALE


# Personalities. These are mixins holding only what a personality changes;
# each concrete student below combines one with MaleNPC or FemaleNPC, so the
# numbers live in one place and a gender-specific class can still override.


class NormalPersonality:
    PERSONALITY_REACTIONS = {
        "knock": NPCReaction(NPCReactionCode.ACKNOWLEDGED, "有人，等一下！"),
        "door_opened": NPCReaction(NPCReactionCode.DISTURBED, "欸！有人啦！"),
    }
    EXCUSE_LINE = "借過一下。"
    BUMP_LINE = "不好意思。"
    NO_CUTTING_LINE = "排隊啦，後面排。"


class DelinquentPersonality:
    DEFAULT_TRAITS = frozenset({"long_use"})
    SPECIAL_BEHAVIORS = ((LongUseBehavior, 0.5),)
    LOCK_CHANCE = 0.5
    CUT_IN_CHANCE = 0.3  # (G4-10: was 0.5; G4-11: 0.15 too easy)
    PERSONALITY_REACTIONS = {
        "knock": NPCReaction(NPCReactionCode.STARTLED, "催什麼催？"),
        "door_opened": NPCReaction(NPCReactionCode.DISTURBED, "你在幹嘛？"),
    }
    EXCUSE_LINE = "擋路了啦！"
    BUMP_LINE = "撞屁啊！"
    NO_CUTTING_LINE = "插什麼隊啊！"
    SHOVES_HARD = True


class LonerPersonality:
    DEFAULT_TRAITS = frozenset({"long_use"})
    SPECIAL_BEHAVIORS = ((LongUseBehavior, 0.4),)
    LOCK_CHANCE = 0.95
    CUT_IN_CHANCE = 0.0
    PERSONALITY_REACTIONS = {
        "knock": NPCReaction(NPCReactionCode.ACKNOWLEDGED, "……有人。"),
        "door_opened": NPCReaction(NPCReactionCode.STARTLED, "等、等一下！"),
    }
    EXCUSE_LINE = "……借過。"
    BUMP_LINE = "……痛。"
    NO_CUTTING_LINE = "……我先來的。"


class MaleNormalStudent(NormalPersonality, MaleNPC):
    pass


class MaleDelinquentStudent(DelinquentPersonality, MaleNPC):
    pass


class MaleLonerStudent(LonerPersonality, MaleNPC):
    pass


class FemaleNormalStudent(NormalPersonality, FemaleNPC):
    pass


class FemaleDelinquentStudent(DelinquentPersonality, FemaleNPC):
    pass


class FemaleLonerStudent(LonerPersonality, FemaleNPC):
    pass
