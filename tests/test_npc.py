import pytest

from behavior import (
    BehaviorContext,
    LongUseBehavior,
    NPCBehavior,
    NormalUseBehavior,
)
from map_data import MENS_RESTROOM_MAP
from npc import KNOCK_LINES, MaleDelinquentStudent, MaleLonerStudent, MaleNormalStudent, NPC
from stall import NPCReaction, NPCReactionCode
from stall_manager import StallManager


def test_npc_types_have_identity_traits_and_current_behavior() -> None:
    normal = MaleNormalStudent("npc-normal", "Normal")
    delinquent = MaleDelinquentStudent("npc-delinquent", "Delinquent")
    loner = MaleLonerStudent("npc-loner", "Loner")

    assert normal.npc_id == "npc-normal"
    assert normal.name == "Normal"
    assert normal.patience == 100
    assert normal.current_stall is None
    assert isinstance(normal.current_behavior, NormalUseBehavior)
    assert delinquent.has_trait("long_use")  # B3-3: smoking and eating as one
    assert loner.has_trait("long_use")
    assert not normal.has_trait("long_use")


def test_a_long_use_takes_the_npcs_own_lines() -> None:
    """B3-3: nobody can tell from outside what someone in there does: the
    knock and door lines are the personality's, besides KNOCK_LINES."""
    for npc_type in (MaleDelinquentStudent, MaleLonerStudent):
        quiet = npc_type("npc-quiet", "Quiet")
        long = npc_type("npc-long", "Long", behavior=LongUseBehavior(), behavior_context={"long_use_allowed": True})
        assert long.on_door_opened() == quiet.on_door_opened()
        own = npc_type.PERSONALITY_REACTIONS["knock"].message
        assert {long.on_knock().message for _ in range(40)} == {own, *KNOCK_LINES}


def test_special_behavior_requires_npc_traits_and_context() -> None:
    delinquent = MaleDelinquentStudent("npc-delinquent", "Delinquent")
    normal = MaleNormalStudent("npc-normal", "Normal")
    long = LongUseBehavior()

    assert long.can_start(delinquent) is False
    assert long.can_start(delinquent, {"long_use_allowed": True}) is True
    assert long.can_start(normal, {"long_use_allowed": True}) is False
    assert isinstance(delinquent.current_behavior, NormalUseBehavior)
    assert delinquent.change_behavior(long) is False
    assert isinstance(delinquent.current_behavior, NormalUseBehavior)
    assert delinquent.change_behavior(
        long,
        {"long_use_allowed": True},
    ) is True
    assert delinquent.current_behavior is long


def test_same_normal_behavior_keeps_npc_personality_differences() -> None:
    students = (
        MaleNormalStudent("npc-normal", "Normal", behavior=NormalUseBehavior()),
        MaleDelinquentStudent(
            "npc-delinquent",
            "Delinquent",
            behavior=NormalUseBehavior(),
        ),
        MaleLonerStudent("npc-loner", "Loner", behavior=NormalUseBehavior()),
    )

    knock_lines = [type(student).PERSONALITY_REACTIONS["knock"].message for student in students]
    door_reactions = [student.on_door_opened() for student in students]

    assert len(set(knock_lines)) == 3
    for student, line in zip(students, knock_lines):  # B3-3: or one of KNOCK_LINES
        assert student.on_knock().message in (line, *KNOCK_LINES)
    assert len({reaction.message for reaction in door_reactions}) == 3


def test_constructor_rejects_special_behavior_without_start_context() -> None:
    with pytest.raises(ValueError, match="cannot start"):
        MaleDelinquentStudent(
            "npc-delinquent",
            "Delinquent",
            behavior=LongUseBehavior(),
        )

    npc = MaleDelinquentStudent(
        "npc-delinquent",
        "Delinquent",
        behavior=LongUseBehavior(),
        behavior_context={"long_use_allowed": True},
    )
    assert isinstance(npc.current_behavior, LongUseBehavior)


def test_stall_knocks_reduce_patience_without_ending_occupancy() -> None:
    manager = StallManager.from_map_data(MENS_RESTROOM_MAP)
    stall = next(iter(manager.stalls.values()))
    npc = MaleNormalStudent("npc-patient", "Patient", patience=7)
    manager.enter_stall(npc, stall)

    stall.knock()
    assert npc.patience == 2
    assert stall.occupant is npc
    assert npc.current_stall is stall

    stall.knock()
    stall.knock()

    assert npc.patience == 0
    assert stall.occupant is npc
    assert npc.current_stall is stall


class RecordingBehavior(NPCBehavior):
    def __init__(self) -> None:
        self.calls: list[str] = []

    def can_start(
        self,
        npc: NPC,
        context: BehaviorContext | None = None,
    ) -> bool:
        self.calls.append("can_start")
        return context is not None and context.get("allowed") is True

    def on_start(self, npc: NPC) -> None:
        self.calls.append("on_start")

    def update(self, npc: NPC, dt: float) -> None:
        self.calls.append("update")

    def on_knock(self, npc: NPC) -> NPCReaction:
        self.calls.append("on_knock")
        return NPCReaction(NPCReactionCode.ACKNOWLEDGED, "Noted.")

    def on_door_opened(self, npc: NPC) -> NPCReaction:
        self.calls.append("on_door_opened")
        return NPCReaction(NPCReactionCode.DISTURBED, "Interrupted.")

    def on_end(self, npc: NPC) -> None:
        self.calls.append("on_end")


def test_behavior_lifecycle_hooks_and_current_behavior_switch() -> None:
    npc = MaleNormalStudent("npc-lifecycle", "Lifecycle")
    behavior = RecordingBehavior()

    assert npc.change_behavior(behavior, {"allowed": False}) is False
    assert isinstance(npc.current_behavior, NormalUseBehavior)
    assert behavior.calls == ["can_start"]

    assert npc.change_behavior(behavior, {"allowed": True}) is True
    npc.update_behavior(0.25)
    npc.on_knock()
    npc.on_door_opened()
    npc.end_behavior()

    assert npc.current_behavior is behavior
    assert behavior.calls == [
        "can_start",
        "can_start",
        "on_start",
        "update",
        "on_knock",
        "on_door_opened",
        "on_end",
    ]


def test_constructor_validates_and_starts_injected_behavior() -> None:
    rejected_behavior = RecordingBehavior()
    with pytest.raises(ValueError, match="cannot start"):
        MaleNormalStudent(
            "npc-rejected",
            "Rejected",
            behavior=rejected_behavior,
            behavior_context={"allowed": False},
        )
    assert rejected_behavior.calls == ["can_start"]

    accepted_behavior = RecordingBehavior()
    npc = MaleNormalStudent(
        "npc-accepted",
        "Accepted",
        behavior=accepted_behavior,
        behavior_context={"allowed": True},
    )

    assert npc.current_behavior is accepted_behavior
    assert accepted_behavior.calls == ["can_start", "on_start"]
