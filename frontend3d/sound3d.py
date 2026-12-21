"""G5-1: the sounds. Each frame what the game is (a Snapshot) is set beside
the frame before's, and what happened between plays (cues): the bell when
a class starts and ends, the stall doors (a creak opening and shutting,
the bolt), the flush when someone in a stall is done, the player's knock,
the menus (hover, confirm), the failure and the results; G4-7: the belly
rumbling as an omen starts (a cramp coming, or a false alarm told as one);
G4-8: a click as an achievement is reached (the menus' confirm, for now). Only read, as the
rest of frontend3d: nothing of the game's is changed, so the replay is the
same with sound or without.

The sounds are assets/sounds/game (tools/make_sounds.py). A restroom's
(the doors, the bolts, the flushes) are heard only by a player in that
restroom (the user); which way they are is not heard yet (G5-2).
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parent.parent
SOUNDS = ROOT / "assets" / "sounds" / "game"
# How loud each plays (0..1; the files are all one loudness).
VOLUME = {
    "bell": 0.8, "creak": 0.55, "lock": 1.0, "unlock": 1.0, "knock": 0.9, "flush": 0.75,
    "hover": 0.5, "confirm": 0.7, "pass": 0.9, "fail_female": 0.9, "fail_male": 0.9, "failing": 0.8,
    "growl": 0.9, "achieved": 0.8,
    # G5-3 (the user)
    "spotted": 1.0, "poop": 0.9, "barged": 0.9, "cut_in": 0.9, "joined": 0.8, "lost": 0.8,
    "push": 0.8, "class": 0.6, "npc_fart": 0.7, "running": 0.6,
}
# G5-3: the panting goes on while the player runs, and stops once they have
# not run this long (a frame's slower step, against a wall, does not cut it)
PANT_STOP_S = 0.3
# G5-3: each its own copy, a little higher or lower (several at once)
SPREAD = ("creak", "push", "npc_fart")
VARIANTS = {"creak": ("creak1", "creak2", "creak3"), "flush": ("flush1", "flush2", "flush3"), "growl": ("growl1", "growl2", "growl3"),
            "achieved": ("confirm",)}
# The bolt apart from the door's creak (the user could not hear an NPC's):
# one locks once the door has shut, and unlocks before it opens (both the
# same frame in the game).
BOLT_AFTER_S = 0.35
PITCH_SPREAD = 0.08  # the creaks and flushes not all alike: their rate, +- this


class Cue(NamedTuple):
    name: str  # of VOLUME
    room: str | None = None  # the restroom it is in (map_data.restroom_id); None: heard everywhere


@dataclass
class Snapshot:
    """What the sounds go by, in one frame."""

    state: object = None  # scenes.GameState
    gender: str = "male"
    doors: dict[str, tuple[bool, bool, str]] = field(default_factory=dict)  # open, locked, its restroom
    using: dict[str, str] = field(default_factory=dict)  # NPCs in a stall: the restroom
    room: str | None = None  # the restroom the player is in
    focus: object = None  # the menu's button under the pointer or chosen (None: none)
    menu: str | None = None  # Menu.style of the menu shown
    omen: bool = False  # G4-7: the felt urgency's omen (felt_urgency.FeltUrgency.omen)
    achieved: int = 0  # G4-8: how many achievements reached this game
    # G5-3: seen in the other gender's restroom, to get away (caught.Watch.spotted)
    spotted: bool = False
    joined: int = 0  # places got in a line (all restrooms' StallLines)
    lost: int = 0  # and lost
    barged: int = 0  # doors pushed open on someone (scenes.SceneManager's)
    cut_in: int = 0
    pushes: int = 0
    poop: int = 0
    running: bool = False  # the player running (scenes.SceneManager.running)


def snapshot(manager, scene, menu=None, pointer=None) -> Snapshot:
    """Read the game (``scene``: the PlayScene, or None)."""
    from npc_trip import TripPhase

    session = manager.character_session
    now = Snapshot(manager.state, session.gender if session is not None else "male")
    now.omen = manager.felt is not None and manager.felt.omen
    now.achieved = len(manager.rewards.achievements.earned)
    from scenes import GameState

    watch = getattr(manager, "watch", None)
    now.spotted = manager.state is GameState.PLAYING and watch is not None and watch.spotted
    now.running = manager.state is GameState.PLAYING and getattr(manager, "running", False)
    now.barged = getattr(manager, "barged_count", 0)
    now.cut_in = getattr(manager, "cut_in_count", 0)
    now.pushes = getattr(manager, "push_count", 0)
    now.poop = len(getattr(manager, "poop_found", ()))
    for traffic in manager.school.traffic.values():
        lines = getattr(traffic, "lines", None)
        now.joined += getattr(lines, "joined", 0)
        now.lost += getattr(lines, "lost", 0)
    if menu is not None:
        now.menu = menu.style
        under = menu.button_at(pointer)
        chosen = [button for button in menu.buttons if button.chosen]
        now.focus = (under or (chosen[0] if chosen else None))
        now.focus = None if now.focus is None else now.focus.action
    if scene is None:
        return now
    now.room = room_of(scene, manager.player.rect.center) if manager.player is not None else None
    for floor, game_map in sorted(getattr(scene, "maps", {}).items()):
        for stall_id, stall in game_map.stall_manager.stalls.items():
            locked = stall.lock_state.name == "LOCKED"
            now.doors[f"{floor}:{stall_id}"] = (not stall.door.is_fully_closed, locked, stall.restroom_id)
    for room_id, traffic in manager.school.traffic.items():
        for trip in traffic.trips:
            if trip.phase is TripPhase.USING:
                now.using[trip.npc.npc_id] = room_id
    return now


def room_of(scene, point) -> str | None:
    """The restroom of the player's floor ``point`` is in (its doorway
    too), if any."""
    plan = getattr(scene, "plan", None)
    for room in getattr(plan, "npc_restrooms", ()):
        x, y, width, height = room.map.walkable_bounds
        if x <= point[0] < x + width and y <= point[1] < y + height:
            return room.room_id
    return None


def cues(before: Snapshot | None, now: Snapshot) -> list[Cue]:
    """What happened between two frames, to be heard."""
    from scenes import GameState

    if before is None:
        return []
    found: list[Cue] = []
    if now.state is not before.state:
        if now.state is GameState.IN_CLASS:
            found.append(Cue("class"))  # the class starts (G5-3: its music, not the bell)
        elif now.state is GameState.PLAYING and before.state is not GameState.PAUSED:
            found.append(Cue("bell"))  # a break starts (after a class, or the first)
        elif now.state is GameState.FAILING:
            found.append(Cue("failing"))
        elif now.state is GameState.SUCCESS:
            found += [Cue("flush"), Cue("pass")]
        elif now.state is GameState.GAME_OVER:
            found.append(Cue("fail_female" if now.gender == "female" else "fail_male"))
    if now.menu is not None and now.menu == before.menu and now.focus is not None and now.focus != before.focus:
        found.append(Cue("hover"))
    if now.state is GameState.PLAYING and before.state is GameState.PLAYING:
        for key, (opened, locked, where) in now.doors.items():
            if key not in before.doors:
                continue
            was_open, was_locked, _ = before.doors[key]
            if opened != was_open:
                found.append(Cue("creak", where))
            if locked != was_locked:
                found.append(Cue("lock" if locked else "unlock", where))
        for npc_id, where in before.using.items():
            if npc_id not in now.using:  # done (the flush, then the bolt)
                found.append(Cue("flush", where))
        if now.omen and not before.omen:
            found.append(Cue("growl"))  # (heard wherever the player is: their own belly)
        if now.achieved > before.achieved:
            found.append(Cue("achieved"))
        # G5-3 (the user)
        if now.spotted and not before.spotted:
            found.append(Cue("spotted"))
        for npc_id, where in now.using.items():
            if npc_id not in before.using:
                found.append(Cue("npc_fart", where))
        for name in ("joined", "lost", "barged", "cut_in", "poop"):
            if getattr(now, name) > getattr(before, name):
                found.append(Cue(name))
    if now.pushes > before.pushes:
        found.append(Cue("push"))  # (the last one's frame is the success's)
    return found


def stops(before: Snapshot | None, now: Snapshot) -> list[str]:
    """G5-3: sounds to be cut short: the class's music, the class over;
    the spotted one, got away."""
    from scenes import GameState

    if before is None:
        return []
    cut = []
    if before.state is GameState.IN_CLASS and now.state is not GameState.IN_CLASS:
        cut.append("class")
    if before.spotted and not now.spotted and now.state is GameState.PLAYING:
        cut.append("spotted")
    return cut


def timing(found: list[Cue]) -> list[tuple[float, Cue]]:
    """When each is heard (seconds from now): a lock after the door's
    creak, an unlock before the creak of a door opening in its restroom."""
    unlocked = {cue.room for cue in found if cue.name == "unlock"}
    timed = []
    for cue in found:
        late = cue.name == "lock" or cue.name == "creak" and cue.room in unlocked
        timed.append((BOLT_AFTER_S if late else 0.0, cue))
    return timed


def loudness(cue: Cue, room: str | None) -> float:
    """How loud ``cue`` is to a player in ``room`` (0: not heard)."""
    if cue.room is not None and cue.room != room:
        return 0.0
    return VOLUME[cue.name]


class Sounds:
    """Plays the cues through Panda3D's sound effects (Game3D's)."""

    def __init__(self, base) -> None:
        self.base = base
        self.before: Snapshot | None = None
        self.loaded: dict[str, object] = {}
        self.random = random.Random("sounds")  # not the game's
        self.bell = None
        self.waiting: list[tuple[float, Cue, float]] = []  # when, what, how loud
        self.pant_off_since: float | None = None  # G5-3: since when not running (None: running)

    def _sound(self, name: str):
        if name not in self.loaded:
            from panda3d.core import Filename

            self.loaded[name] = self.base.loader.loadSfx(Filename.fromOsSpecific(str(SOUNDS / f"{name}.wav")))
        return self.loaded[name]

    def play(self, cue: Cue, volume: float) -> None:
        if volume <= 0.0:
            return
        name = self.random.choice(VARIANTS[cue.name]) if cue.name in VARIANTS else cue.name
        if cue.name == "flush" and cue.room is not None or cue.name in SPREAD:
            # Each its own copy (two doors at once), a little higher or lower.
            from panda3d.core import Filename

            sound = self.base.loader.loadSfx(Filename.fromOsSpecific(str(SOUNDS / f"{name}.wav")))
            sound.setPlayRate(1.0 + self.random.uniform(-PITCH_SPREAD, PITCH_SPREAD))
        else:
            sound = self._sound(name)
        if cue.name == "bell" and self.bell is not None:
            self.bell.stop()  # the class bell rings on into the next
        if cue.name == "bell":
            self.bell = sound
        sound.setVolume(volume)
        sound.play()

    def update(self, manager, scene, menu=None, pointer=None) -> list[Cue]:
        now = snapshot(manager, scene, menu, pointer)
        found = cues(self.before, now)
        for name in stops(self.before, now):
            self.stop(name)
        self.before = now
        from time import perf_counter

        clock = perf_counter()
        self.waiting += [(clock + delay, cue, loudness(cue, now.room)) for delay, cue in timing(found)]
        due = [item for item in self.waiting if item[0] <= clock]
        self.waiting = [item for item in self.waiting if item[0] > clock]
        for _, cue, volume in due:
            self.play(cue, volume)
        self.pant(now.running, clock)
        return found

    def pant(self, running: bool, clock: float) -> None:
        """G5-3 (the user): panting, looped, while the player runs."""
        sound = self._sound("running")
        if running:
            self.pant_off_since = None
            if sound.status() != sound.PLAYING:
                sound.setLoop(True)
                sound.setVolume(VOLUME["running"])
                sound.play()
            return
        if self.pant_off_since is None:
            self.pant_off_since = clock
        if clock - self.pant_off_since >= PANT_STOP_S and sound.status() == sound.PLAYING:
            sound.stop()

    def stop(self, name: str) -> None:
        """G5-3: ``name`` (one played from its one copy) cut short."""
        self.waiting = [item for item in self.waiting if item[1].name != name]
        sound = self.loaded.get(name)
        if sound is not None:
            sound.stop()

    def cue(self, name: str) -> None:
        """One the frame cannot see (the knock, a confirm)."""
        self.play(Cue(name), VOLUME[name])
