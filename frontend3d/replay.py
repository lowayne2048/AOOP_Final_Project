"""T1-2a: replay one recorded input in the game's own loop and in the 3D
front end; every frame's state must be the same (docs/T1_PANDA3D_PLAN.md).

    .venv/bin/python -m frontend3d.replay                       # the game's way: pygame events
    .venv/bin/python -m frontend3d.replay --panda [--offscreen]  # input3d + view3d, drawn each frame
    ... --route stairs                                       # T1-2b: the big map's stairs

The input is Panda3D's (button names, the pointer), fixed 1/60 s frames, the
big map with NPCs (seed 7, as main.py --map male). ``--route restroom``
(RF-2b: in place of the V5 room on its own, gone): from just inside 2F's
men's restroom, pause and resume, wait for NPCs to come in, look round
(drag, arrows), walk, run, push a stall's door open, step in, lock it, try F
(locked), use the toilet. T1-2b, ``--route stairs``: from 2F's hallway in
front of the left staircase up to 3F and down to 1F, turning on the
landings and running a flight.
The game's way turns it into what pygame would give the game (its own table
of keys, not input3d's): KEYDOWN / KEYUP, MOUSEBUTTONDOWN and MOUSEMOTION,
held keys, as the Pygame window gave them (game.py; RF-2a removed it and
the drawing from above it did each frame).
"""

from __future__ import annotations

import argparse
import hashlib
import json

from frontend3d.env import load_pygame

FRAME_S = 1 / 60
SEED = 7

# (frames, buttons held, pointer move a frame): the player starts at the
# entrance of 2F's men's restroom (RESTROOM_START) facing north, the stalls
# ahead.
SCRIPT: list[tuple[int, tuple[str, ...], tuple[int, int]]] = [
    (20, (), (0, 0)),
    (2, ("escape",), (0, 0)),  # pause
    (30, ("w",), (0, 0)),  # nothing moves while paused
    (2, ("escape",), (0, 0)),  # resume
    # wait 15.5 s: the first NPCs come in as the player goes into a stall
    # (B3-3: half a second more, clear of a loner on its way out)
    (930, (), (0, 0)),
    (30, ("mouse1",), (4, 0)),  # drag: look right, after him
    (30, ("mouse1",), (-4, 0)),  # and back
    (15, ("mouse1",), (0, -3)),  # look up
    (15, ("mouse1",), (0, 3)),
    (20, ("arrow_left",), (0, 0)),
    (20, ("arrow_right",), (0, 0)),
    (25, ("d",), (0, 0)),  # over to the first stall's line
    (40, ("w",), (0, 0)),
    (20, ("w", "shift"), (0, 0)),  # run
    (40, ("w",), (0, 0)),  # into the door: it swings in
    (60, ("w",), (0, 0)),  # on in
    (120, (), (0, 0)),  # the door swings shut
    (2, ("l",), (0, 0)),  # lock
    (10, (), (0, 0)),
    (2, ("p",), (0, 0)),  # locked: "Unlock the door first"
    (10, (), (0, 0)),
    (2, ("e",), (0, 0)),  # sit down on the toilet (G4-5a)
    (10, (), (0, 0)),
    (2, ("e",), (0, 0)),  # push: all out (the urgency, frozen, is none: one push)
    (60, (), (0, 0)),
]
POINTER_START = (640, 360)
# Map x, y, yaw: where V5 by itself had the player start, in 2F's men's.
RESTROOM_START = (305, 414, -90.0)


# T1-2b: on the big map, from 2F's hallway in front of the left staircase
# (STAIRS_START: map x, y, yaw), facing up its left flight.
STAIRS_SCRIPT: list[tuple[int, tuple[str, ...], tuple[int, int]]] = [
    (20, (), (0, 0)),
    (152, ("w",), (0, 0)),  # up the left flight to the landing halfway up
    (72, ("arrow_right",), (0, 0)),  # turn round on it
    (47, ("a",), (0, 0)),  # across to the right flight: on to 3F
    (152, ("w",), (0, 0)),  # up it to 3F
    (72, ("arrow_left",), (0, 0)),  # turn round
    (152, ("w",), (0, 0)),  # down 3F's flight to the landing
    (47, ("a",), (0, 0)),  # across: back on 2F
    (152, ("s",), (0, 0)),  # backwards down 2F's flight to its hallway
    # M5-3: wait for those going down ahead (the break's crowd going out) to
    # get off the flight (M5-3f: 4 s, now that both staircases are used).
    (240, (), (0, 0)),
    (47, ("d",), (0, 0)),  # over to its flight down
    (71, ("w", "shift"), (0, 0)),  # run down it to the landing over 1F
    (47, ("a",), (0, 0)),  # across: on 1F
    (152, ("s",), (0, 0)),  # backwards down to 1F's hallway
    (30, (), (0, 0)),
]
STAIRS_START = (51, 553, -90.0)
ROUTES = {
    "restroom": {"big_map": "male", "script": SCRIPT, "start": RESTROOM_START},
    "stairs": {"big_map": "male", "script": STAIRS_SCRIPT, "start": STAIRS_START},
}


def start_route(route: str):
    """The game as the route starts it (the same in both runs)."""
    from frontend3d.game3d import new_game

    settings = ROUTES[route]
    manager = new_game(SEED, settings["big_map"])
    manager.urgency_frozen = True  # G1: as it was (a long route may not fail)
    if settings["start"] is not None:
        x, y, yaw = settings["start"]
        player = manager.player
        player.position.update(x - player.width / 2, y - player.height / 2)
        player.yaw_deg = yaw
    return manager


def frames(script=SCRIPT):
    """Each frame's (buttons pressed, released, pointer position)."""
    held: set[str] = set()
    pointer = POINTER_START
    for count, buttons, (dx, dy) in script:
        for index in range(count):
            now = set(buttons)
            pressed, released = sorted(now - held), sorted(held - now)
            held = now
            pointer = (pointer[0] + dx, pointer[1] + dy)
            yield pressed, released, pointer


def frame_count(script=SCRIPT) -> int:
    return sum(count for count, _, _ in script)


def _people_and_stalls(manager) -> tuple:
    player = manager.player
    npcs = []
    queues = []
    for room_id in sorted(manager.school.traffic):
        traffic = manager.school.traffic[room_id]
        for trip in traffic.trips:
            npcs.append((trip.npc.npc_id, tuple(trip.npc.rect), trip.phase.name))
        for queue in traffic.queues:
            queues.append(tuple(getattr(member, "npc_id", repr(member)) for member in queue.members))
    stalls = []
    for room_id in sorted(manager.school.stall_managers):
        for stall_id, stall in sorted(manager.school.stall_managers[room_id].stalls.items()):
            stalls.append((stall_id, stall.availability.name, stall.lock_state.name, round(stall.door.angle_deg, 9)))
    return (
        manager.state.name,
        tuple(player.rect),
        round(player.yaw_deg, 9),
        round(player.pitch_deg, 9),
        tuple(npcs),
        tuple(queues),
        tuple(stalls),
    )


def state(manager) -> tuple:
    scene = manager.current_scene
    message = getattr(scene, "interaction_message", None)
    # T1-2b: on the big map, how high the player and the eyes are.
    heights = tuple(round(float(getattr(scene, name, 0.0)), 9) for name in ("elevation", "eye_elevation"))
    return (*_people_and_stalls(manager), message, manager.floor, heights)


def run_game_loop(route: str = "restroom") -> dict:
    """As the Pygame window's loop saw the input (its own key table)."""
    load_pygame()
    import pygame

    script = ROUTES[route]["script"]
    manager = start_route(route)
    keys = {
        "w": pygame.K_w, "a": pygame.K_a, "s": pygame.K_s, "d": pygame.K_d,
        "e": pygame.K_e, "k": pygame.K_k, "p": pygame.K_p, "l": pygame.K_l, "r": pygame.K_r,
        "shift": pygame.K_LSHIFT, "escape": pygame.K_ESCAPE,
        "arrow_left": pygame.K_LEFT, "arrow_right": pygame.K_RIGHT,
        "arrow_up": pygame.K_UP, "arrow_down": pygame.K_DOWN,
    }
    held: dict[int, bool] = {}
    mouse_left = False
    last_pointer = POINTER_START
    trace = _Trace()
    for pressed, released, pointer in frames(script):
        events = []
        for name in pressed:
            if name == "mouse1":
                mouse_left = True
                events.append((pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=last_pointer), last_pointer))
            else:
                held[keys[name]] = True
                events.append((pygame.event.Event(pygame.KEYDOWN, key=keys[name], mod=0, unicode="", scancode=0), None))
        for name in released:
            if name == "mouse1":
                mouse_left = False
                events.append((pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=last_pointer), None))
            else:
                held[keys[name]] = False
                events.append((pygame.event.Event(pygame.KEYUP, key=keys[name], mod=0, unicode="", scancode=0), None))
        rel = (pointer[0] - last_pointer[0], pointer[1] - last_pointer[1])
        if rel != (0, 0):
            buttons = (1 if mouse_left else 0, 0, 0)
            events.append((pygame.event.Event(pygame.MOUSEMOTION, pos=pointer, rel=rel, buttons=buttons), None))
        last_pointer = pointer
        for event, position in events:
            if event.type == pygame.MOUSEBUTTONDOWN:
                manager.handle_event(event, position)
            else:
                manager.handle_event(event)
        pressed_keys = _Held(held)
        manager.turn_view(FRAME_S, pressed_keys)
        manager.update(FRAME_S, pressed_keys)
        trace.add(manager)
    return trace.result()


def run_panda(route: str = "restroom", offscreen: bool = False) -> dict:
    """Through input3d and view3d, Panda3D drawing every frame."""
    load_pygame()
    from frontend3d.env import configure, driver_info

    configure("T1-2a replay", size=(640, 360), offscreen=offscreen)
    from direct.showbase.ShowBase import ShowBase

    from frontend3d.camera3d import setup_lens
    from frontend3d.game3d import Frontend, use_sky

    script = ROUTES[route]["script"]
    manager = start_route(route)
    base = ShowBase()
    setup_lens(base.camLens, 640 / 360)
    use_sky(base)
    from frontend3d.lighting3d import Lighting

    frontend = Frontend(manager, base.render, base.camera, Lighting(base.render))
    frontend.input.pointer(POINTER_START)
    trace = _Trace()
    for pressed, released, pointer in frames(script):
        for name in pressed:
            frontend.input.press(name)
        for name in released:
            frontend.input.release(name)
        frontend.input.pointer(pointer)
        frontend.step(FRAME_S)
        base.graphicsEngine.renderFrame()
        trace.add(manager)
    result = trace.result()
    result["driver"] = driver_info(base)["renderer"]
    base.destroy()
    return result


class _Held(dict):
    def __getitem__(self, key) -> bool:
        return self.get(key, False)


class _Trace:
    def __init__(self) -> None:
        self.digest = hashlib.sha256()
        self.frames = 0
        self.seen: dict[str, set] = {"states": set(), "messages": set(), "locks": set(), "phases": set(), "floors": set()}
        self.lowest = self.highest = 0.0
        self.max_door = 0.0
        self.first = self.last = None

    def add(self, manager) -> None:
        now = state(manager)
        self.digest.update(repr(now).encode())
        self.frames += 1
        self.first = self.first or now
        self.last = now
        game_state, _, _, _, npcs, _, stalls, message, floor, heights = now
        self.seen["floors"].add(floor)
        self.lowest = min(self.lowest, (floor - 1) * 180 + heights[0])
        self.highest = max(self.highest, (floor - 1) * 180 + heights[0])
        self.seen["states"].add(game_state)
        if message:
            self.seen["messages"].add(message)
        for stall_id, _, lock, angle in stalls:
            if stall_id.startswith("mens-"):
                self.seen["locks"].add(lock)
                self.max_door = max(self.max_door, abs(angle))
        self.seen["phases"].update(phase for _, _, phase in npcs)

    def result(self) -> dict:
        return {
            "frames": self.frames,
            "digest": self.digest.hexdigest(),
            "states": sorted(self.seen["states"]),
            "messages": sorted(self.seen["messages"]),
            "locks": sorted(self.seen["locks"]),
            "max_door_deg": round(self.max_door, 3),
            "npcs": len(self.last[4]),
            "phases": sorted(self.seen["phases"]),
            "player_moved": self.first[1] != self.last[1],
            "floors": sorted(self.seen["floors"]),
            "heights": [round(self.lowest, 3), round(self.highest, 3)],  # over the ground floor's floor
            "last_floor": self.last[8],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panda", action="store_true")
    parser.add_argument("--offscreen", action="store_true")
    parser.add_argument("--route", choices=sorted(ROUTES), default="restroom")
    args = parser.parse_args()
    result = run_panda(args.route, args.offscreen) if args.panda else run_game_loop(args.route)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
