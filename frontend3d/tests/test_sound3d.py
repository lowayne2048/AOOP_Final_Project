"""G5-1: what is heard, read from the game frame by frame (sound3d)."""

from __future__ import annotations

import wave

import pytest

from frontend3d import sound3d
from frontend3d.sound3d import SOUNDS, VARIANTS, VOLUME, Cue, Snapshot, cues, loudness
from map_data import restroom_id
from scenes import GameState


def _heard(before: Snapshot, now: Snapshot) -> list[str]:
    return [cue.name for cue in cues(before, now)]


def test_the_bell_rings_when_a_class_starts_and_when_it_ends() -> None:
    playing, in_class = Snapshot(GameState.PLAYING), Snapshot(GameState.IN_CLASS)
    assert _heard(playing, in_class) == ["bell"]
    assert _heard(in_class, playing) == ["bell"]
    assert _heard(Snapshot(GameState.FLY_IN), playing) == ["bell"]  # the first break
    assert _heard(Snapshot(GameState.PAUSED), playing) == []  # only back from the pause


def test_the_end_of_a_game_is_heard_each_gender_its_own_failure() -> None:
    assert _heard(Snapshot(GameState.PLAYING), Snapshot(GameState.FAILING)) == ["failing"]
    assert _heard(Snapshot(GameState.PLAYING), Snapshot(GameState.SUCCESS)) == ["flush", "pass"]
    assert _heard(Snapshot(GameState.FAILING, "female"), Snapshot(GameState.GAME_OVER, "female")) == ["fail_female"]
    assert _heard(Snapshot(GameState.FAILING, "male"), Snapshot(GameState.GAME_OVER, "male")) == ["fail_male"]


def test_a_door_creaks_both_ways_and_its_bolt_is_heard() -> None:
    where = restroom_id("mens", 2)
    shut = Snapshot(GameState.PLAYING, doors={"2:a": (False, False, where)})
    opened = Snapshot(GameState.PLAYING, doors={"2:a": (True, False, where)})
    locked = Snapshot(GameState.PLAYING, doors={"2:a": (False, True, where)})
    assert cues(shut, opened) == [Cue("creak", where)]
    assert cues(opened, shut) == [Cue("creak", where)]
    assert cues(shut, locked) == [Cue("lock", where)]
    assert cues(locked, shut) == [Cue("unlock", where)]
    # Not between breaks (the doors are made anew) nor a door just made.
    assert "creak" not in _heard(Snapshot(GameState.IN_CLASS, doors=shut.doors), opened)
    assert cues(Snapshot(GameState.PLAYING), opened) == []


def test_someone_done_in_a_stall_flushes() -> None:
    where = restroom_id("womens", 1)
    using = Snapshot(GameState.PLAYING, using={"1-2-3": where})
    assert cues(using, Snapshot(GameState.PLAYING)) == [Cue("flush", where)]
    assert cues(Snapshot(GameState.PLAYING), using) == []


def test_the_belly_rumbles_once_as_an_omen_starts() -> None:
    """G4-7 (the user): before a cramp the belly rumbles."""
    calm, omen = Snapshot(GameState.PLAYING), Snapshot(GameState.PLAYING, omen=True)
    assert cues(calm, omen) == [Cue("growl")]
    assert cues(omen, omen) == [] and cues(omen, calm) == []
    assert _heard(Snapshot(GameState.PAUSED, omen=True), omen) == []  # (not again back from the pause)
    assert loudness(Cue("growl"), None) > 0 and loudness(Cue("growl"), restroom_id("mens", 2)) > 0
    assert len(VARIANTS["growl"]) == 3


def test_an_achievement_reached_clicks() -> None:
    """G4-8: one for each time any are reached (the menus' confirm for now)."""
    from achievements import Earned
    from scenes import SceneManager

    assert cues(Snapshot(GameState.PLAYING), Snapshot(GameState.PLAYING, achieved=1)) == [Cue("achieved")]
    assert cues(Snapshot(GameState.PLAYING, achieved=1), Snapshot(GameState.PLAYING, achieved=1)) == []
    assert VARIANTS["achieved"] == ("confirm",)
    manager = SceneManager(npc_traffic=False, rng_seed=3)
    manager.start_game("male")
    assert sound3d.snapshot(manager, None).achieved == 0
    manager.rewards.achievements.earned.append(Earned("放風", 1, 2.0))
    assert sound3d.snapshot(manager, None).achieved == 1


def test_the_game_tells_the_sounds_of_its_omen() -> None:
    from scenes import SceneManager

    manager = SceneManager(npc_traffic=False, rng_seed=3)
    manager.start_game("male")
    assert not sound3d.snapshot(manager, None).omen
    manager.felt.cramps.soon(0.0)
    from tests.big_map import keys

    manager.update(1 / 60, keys())
    assert sound3d.snapshot(manager, None).omen


def test_the_menus_click_when_another_button_is_pointed_at() -> None:
    before = Snapshot(GameState.START, focus="male", menu="choose")
    assert _heard(before, Snapshot(GameState.START, focus="female", menu="choose")) == ["hover"]
    assert _heard(before, Snapshot(GameState.START, focus="male", menu="choose")) == []
    assert _heard(before, Snapshot(GameState.START, focus=None, menu="choose")) == []


def test_a_restrooms_sounds_are_heard_only_in_it() -> None:
    """The user: only by a player in that restroom."""
    door = Cue("creak", restroom_id("mens", 2))
    assert loudness(door, restroom_id("mens", 2)) == pytest.approx(VOLUME["creak"])
    assert loudness(door, restroom_id("womens", 2)) == 0.0
    assert loudness(door, None) == 0.0  # in the hallway
    assert loudness(Cue("bell"), None) == VOLUME["bell"]


def test_where_the_player_is_tells_the_restroom() -> None:
    from floor_plan import floor_plan
    from frontend3d.sound3d import room_of

    class Scene:
        plan = floor_plan(2)

    for room in Scene.plan.npc_restrooms:
        x, y, width, height = room.map.walkable_bounds
        assert room_of(Scene, (x + width / 2, y + height / 2)) == room.room_id
    assert room_of(Scene, (-50, -50)) is None


def test_the_replay_to_the_toilet_is_heard_door_bolt_flush_and_pass() -> None:
    """The whole replay (2F men's): the player's door, its bolt and the end."""
    from frontend3d.tests.test_game3d import _frontend, _play
    from frontend3d import replay

    frontend = _frontend()
    heard: list[str] = []
    before = None
    for frame in range(replay.frame_count()):
        _play(frontend, frame + 1)
        now = sound3d.snapshot(frontend.manager, frontend.view.game_scene())
        heard += [cue.name for cue in cues(before, now)]
        before = now
    assert {"creak", "lock", "unlock"} <= set(heard)
    assert now.room is not None  # by the toilet, in the restroom
    assert heard[-2:] == ["flush", "pass"]


def test_every_sound_is_made() -> None:
    names = {name for cue in VOLUME for name in VARIANTS.get(cue, (cue,))}
    for name in names:
        with wave.open(str(SOUNDS / f"{name}.wav")) as made:
            assert made.getnchannels() == 1 and 0.02 < made.getnframes() / made.getframerate() < 15


def test_the_bolt_is_heard_apart_from_the_creak() -> None:
    """The user: an NPC's bolt was lost in the creak (both in one frame)."""
    from frontend3d.sound3d import BOLT_AFTER_S, timing

    room = restroom_id("mens", 2)
    opening = timing([Cue("unlock", room), Cue("creak", room)])
    assert opening == [(0.0, Cue("unlock", room)), (BOLT_AFTER_S, Cue("creak", room))]
    assert timing([Cue("lock", room)]) == [(BOLT_AFTER_S, Cue("lock", room))]
    assert timing([Cue("creak", room)]) == [(0.0, Cue("creak", room))]  # a door alone
