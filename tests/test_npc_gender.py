"""Task 05A-1: NPCs are male or female, and use only their own restroom."""

from random import Random

import pygame
import pytest

from behavior import EatingBehavior, SmokingBehavior
from gender import Gender
from map_data import HALLWAY_MAP, MENS_RESTROOM_MAP, WOMENS_RESTROOM_MAP
from npc import (
    NPC,
    DelinquentPersonality,
    FemaleDelinquentStudent,
    FemaleLonerStudent,
    FemaleNPC,
    FemaleNormalStudent,
    LonerPersonality,
    MaleDelinquentStudent,
    MaleLonerStudent,
    MaleNPC,
    MaleNormalStudent,
    NormalPersonality,
)
from layout_prototypes import BODIES, SPEED_SCALE
from restroom_traffic import RestroomTraffic
from tests.big_map import npc_restroom, restroom_traffic
from traffic_settings import TrafficSettings
from scenes import SceneManager
from stall import ResultCode
from stall_manager import StallManager


@pytest.fixture(autouse=True)
def initialize_pygame_font() -> None:
    pygame.font.init()


MALE_STUDENTS = (MaleNormalStudent, MaleDelinquentStudent, MaleLonerStudent)
FEMALE_STUDENTS = (FemaleNormalStudent, FemaleDelinquentStudent, FemaleLonerStudent)
PERSONALITY_PAIRS = (
    (NormalPersonality, MaleNormalStudent, FemaleNormalStudent),
    (DelinquentPersonality, MaleDelinquentStudent, FemaleDelinquentStudent),
    (LonerPersonality, MaleLonerStudent, FemaleLonerStudent),
)


# --- Class hierarchy -----------------------------------------------------------


def test_base_npc_cannot_be_created_without_a_gender() -> None:
    with pytest.raises(TypeError, match="no gender"):
        NPC("npc", "Nobody")


@pytest.mark.parametrize(("npc_type", "gender"), [(MaleNPC, Gender.MALE), (FemaleNPC, Gender.FEMALE)])
def test_plain_gender_npcs_can_be_created(npc_type: type[NPC], gender: Gender) -> None:
    npc = npc_type("npc", "Plain")

    assert npc.gender is gender


@pytest.mark.parametrize("npc_type", MALE_STUDENTS)
def test_male_students_inherit_from_male_npc(npc_type: type[NPC]) -> None:
    npc = npc_type("npc", "Male")

    assert isinstance(npc, MaleNPC)
    assert not isinstance(npc, FemaleNPC)
    assert npc.gender is Gender.MALE


@pytest.mark.parametrize("npc_type", FEMALE_STUDENTS)
def test_female_students_inherit_from_female_npc(npc_type: type[NPC]) -> None:
    npc = npc_type("npc", "Female")

    assert isinstance(npc, FemaleNPC)
    assert not isinstance(npc, MaleNPC)
    assert npc.gender is Gender.FEMALE


def test_gender_matches_the_player_gender_strings() -> None:
    assert MaleNPC("m", "M").gender == "male"
    assert FemaleNPC("f", "F").gender == "female"


@pytest.mark.parametrize(("personality", "male_type", "female_type"), PERSONALITY_PAIRS)
def test_both_genders_share_the_same_personality(
    personality: type,
    male_type: type[NPC],
    female_type: type[NPC],
) -> None:
    male = male_type("m", "M")
    female = female_type("f", "F")

    assert isinstance(male, personality)
    assert isinstance(female, personality)
    assert male.traits == female.traits
    assert male_type.LOCK_CHANCE == female_type.LOCK_CHANCE
    assert male_type.SPECIAL_BEHAVIORS == female_type.SPECIAL_BEHAVIORS
    assert male.on_knock() == female.on_knock()
    assert male.on_door_opened() == female.on_door_opened()


def test_female_special_students_can_start_their_special_behaviors() -> None:
    smoker = FemaleDelinquentStudent(
        "f-smoker",
        "Smoker",
        behavior=SmokingBehavior(),
        behavior_context={"smoking_allowed": True},
    )
    eater = FemaleLonerStudent(
        "f-eater",
        "Eater",
        behavior=EatingBehavior(),
        behavior_context={"eating_allowed": True},
    )

    assert isinstance(smoker.current_behavior, SmokingBehavior)
    assert isinstance(eater.current_behavior, EatingBehavior)


# --- Restrooms admit only their own gender -------------------------------------


def test_restroom_maps_have_a_gender() -> None:
    assert MENS_RESTROOM_MAP.gender is Gender.MALE
    assert WOMENS_RESTROOM_MAP.gender is Gender.FEMALE
    assert HALLWAY_MAP.gender is None
    assert StallManager.from_map_data(MENS_RESTROOM_MAP).gender is Gender.MALE
    assert StallManager.from_map_data(WOMENS_RESTROOM_MAP).gender is Gender.FEMALE


@pytest.mark.parametrize(
    ("map_data", "npc_type"),
    [
        (MENS_RESTROOM_MAP, FemaleNormalStudent),
        (MENS_RESTROOM_MAP, FemaleNPC),
        (WOMENS_RESTROOM_MAP, MaleNormalStudent),
        (WOMENS_RESTROOM_MAP, MaleNPC),
    ],
)
def test_npc_cannot_enter_the_other_genders_restroom(map_data, npc_type: type[NPC]) -> None:
    manager = StallManager.from_map_data(map_data)
    stall = next(iter(manager.stalls.values()))
    npc = npc_type("npc", "Wrong room")

    result = manager.enter_stall(npc, stall)

    assert not result.success
    assert result.result_code is ResultCode.WRONG_RESTROOM
    assert not result.state_changed
    assert stall.occupant is None
    assert npc.current_stall is None


@pytest.mark.parametrize(
    ("map_data", "npc_type"),
    [(MENS_RESTROOM_MAP, MaleNormalStudent), (WOMENS_RESTROOM_MAP, FemaleNormalStudent)],
)
def test_npc_can_enter_its_own_restroom(map_data, npc_type: type[NPC]) -> None:
    manager = StallManager.from_map_data(map_data)
    stall = next(iter(manager.stalls.values()))
    npc = npc_type("npc", "Right room")

    result = manager.enter_stall(npc, stall)

    assert result.success
    assert stall.occupant is npc


def test_manager_without_gender_admits_anyone() -> None:
    manager = StallManager("mens", MENS_RESTROOM_MAP.stalls)
    first, second = list(manager.stalls.values())[:2]

    assert manager.gender is None
    assert manager.enter_stall(MaleNPC("m", "M"), first).success
    assert manager.enter_stall(FemaleNPC("f", "F"), second).success


# --- Traffic -------------------------------------------------------------------


def _busy_settings() -> TrafficSettings:
    # Frequent arrivals, so many NPCs come through in a short simulation.
    return TrafficSettings(arrival_interval_s=(0.5, 1.0))


@pytest.mark.parametrize(("room_id", "gender"), [("mens", Gender.MALE), ("womens", Gender.FEMALE)])
def test_traffic_only_brings_npcs_of_the_restrooms_gender(room_id: str, gender: Gender) -> None:
    traffic = restroom_traffic(room_id, 5, _busy_settings())  # RF-3a: the big map's, on its own
    manager = traffic.stall_manager
    traffic.populate_initial()
    seen: set[NPC] = set()

    for _ in range(60 * 60):
        traffic.update(1 / 60)
        for stall in manager.stalls.values():
            stall.update_door(1 / 60)
        seen |= traffic.npcs

    assert len(seen) >= 5
    assert {npc.gender for npc in seen} == {gender}


def test_traffic_needs_a_restroom_with_a_gender() -> None:
    room = npc_restroom("mens")
    manager = StallManager("mens", room.map.stalls)

    with pytest.raises(ValueError, match="gender"):
        RestroomTraffic(
            manager, Random(0), layout=room.map.npc_layout, bodies=BODIES, speed_scale=SPEED_SCALE
        )


def test_traffic_settings_reject_npc_types_under_the_wrong_gender() -> None:
    with pytest.raises(ValueError, match="FemaleNormalStudent"):
        TrafficSettings(npc_types={Gender.MALE: ((FemaleNormalStudent, 1.0),)})


def test_game_fills_each_restroom_with_its_own_gender() -> None:
    manager = SceneManager(npc_traffic=True, rng_seed=3)
    manager.start_game("male")

    for restroom_id, gender in (("mens", Gender.MALE), ("womens", Gender.FEMALE)):
        occupants = [
            stall.occupant
            for stall in manager.school.traffic[restroom_id].stall_manager.stalls.values()  # (RF-2b: 2F's)
            if stall.occupant is not None
        ]
        assert occupants
        assert all(npc.gender is gender for npc in occupants)
