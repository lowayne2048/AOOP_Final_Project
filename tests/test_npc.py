import pytest

from behavior import (
    BehaviorContext,
    EatingBehavior,
    NPCBehavior,
    NormalUseBehavior,
    SmokingBehavior,
)
from map_data import MENS_RESTROOM_MAP
from npc import MaleDelinquentStudent, MaleLonerStudent, MaleNormalStudent, NPC
from stall import EventCode, NPCReaction, NPCReactionCode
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
    assert delinquent.has_trait("smoker")
    assert loner.has_trait("eats_in_restroom")


def test_npc_behaviors_produce_different_knock_and_door_reactions() -> None:
    normal = MaleNormalStudent(
        "npc-normal",
        "Normal",
        behavior=NormalUseBehavior(),
    )
    delinquent = MaleDelinquentStudent(
        "npc-delinquent",
        "Delinquent",
        behavior=SmokingBehavior(),
        behavior_context={"smoking_allowed": True},
    )
    loner = MaleLonerStudent(
        "npc-loner",
        "Loner",
        behavior=EatingBehavior(),
        behavior_context={"eating_allowed": True},
    )

    knock_reactions = [
        normal.on_knock(),
        delinquent.on_knock(),
        loner.on_knock(),
    ]
    door_reactions = [
        normal.on_door_opened(),
        delinquent.on_door_opened(),
        loner.on_door_opened(),
    ]

    assert len({reaction.message for reaction in knock_reactions}) == 3
    assert len({reaction.message for reaction in door_reactions}) == 3
    assert delinquent.visible_clues == (EventCode.SMOKE,)
    assert loner.visible_clues == (EventCode.EATING,)


def test_special_behavior_requires_npc_traits_and_context() -> None:
    delinquent = MaleDelinquentStudent("npc-delinquent", "Delinquent")
    loner = MaleLonerStudent("npc-loner", "Loner")
    smoking = SmokingBehavior()
    eating = EatingBehavior()

    assert smoking.can_start(delinquent) is False
    assert smoking.can_start(delinquent, {"smoking_allowed": True}) is True
    assert smoking.can_start(loner, {"smoking_allowed": True}) is False
    assert eating.can_start(loner, {"eating_allowed": True}) is True
    assert eating.can_start(delinquent, {"eating_allowed": True}) is False
    assert isinstance(delinquent.current_behavior, NormalUseBehavior)
    assert delinquent.change_behavior(smoking) is False
    assert isinstance(delinquent.current_behavior, NormalUseBehavior)
    assert delinquent.change_behavior(
        smoking,
        {"smoking_allowed": True},
    ) is True
    assert delinquent.current_behavior is smoking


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

    knock_reactions = [student.on_knock() for student in students]
    door_reactions = [student.on_door_opened() for student in students]

    assert len({reaction.message for reaction in knock_reactions}) == 3
    assert len({reaction.message for reaction in door_reactions}) == 3


def test_constructor_rejects_special_behavior_without_start_context() -> None:
    with pytest.raises(ValueError, match="cannot start"):
        MaleDelinquentStudent(
            "npc-delinquent",
            "Delinquent",
            behavior=SmokingBehavior(),
        )

    npc = MaleDelinquentStudent(
        "npc-delinquent",
        "Delinquent",
        behavior=SmokingBehavior(),
        behavior_context={"smoking_allowed": True},
    )
    assert isinstance(npc.current_behavior, SmokingBehavior)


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

    @property
    def visible_clues(self) -> tuple[EventCode, ...]:
        return (EventCode.SMOKE,)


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
    assert npc.visible_clues == (EventCode.SMOKE,)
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
