"""T1-0: the game's simulation, the same with Panda3D drawing in the same
process as without it. V5 with NPCs (seed 7), a fixed input script, fixed
1/60 s frames; every frame's state (player, NPCs and their trip phases,
stalls, doors, lines) goes into a digest.

    .venv/bin/python -m frontend3d.sim_trace            # the game's own environment
    .venv/bin/python -m frontend3d.sim_trace --panda  # with a Panda3D window drawing each frame
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os

FRAMES = 900
FRAME_S = 1 / 60
SEED = 7


class Keys(dict):
    """Held keys, looked up by pygame key constant (as pygame's own)."""

    def __missing__(self, key) -> bool:
        return False


def script(frame: int, pygame) -> Keys:
    """Walk in, turn, run on, stop; the same every time."""
    keys = Keys()
    if 30 <= frame < 250 or 330 <= frame < 520:
        keys[pygame.K_w] = True
    if 250 <= frame < 330:
        keys[pygame.K_LEFT] = True
    if 420 <= frame < 520:
        keys[pygame.K_LSHIFT] = True
    if 600 <= frame < 700:
        keys[pygame.K_a] = True
    return keys


def state(manager) -> tuple:
    player = manager.player
    npcs = []
    queues = []
    for room_id in sorted(manager.traffic):
        traffic = manager.traffic[room_id]
        for trip in traffic.trips:
            npcs.append((trip.npc.npc_id, tuple(trip.npc.rect), trip.phase.name))
        for queue in traffic.queues:
            queues.append(tuple(getattr(member, "npc_id", repr(member)) for member in queue.members))
    stalls = []
    for room_id in sorted(manager.stall_managers):
        for stall_id, stall in sorted(manager.stall_managers[room_id].stalls.items()):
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


def run(frames: int = FRAMES, panda: bool = False, offscreen: bool = False) -> dict:
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    # SDL would turn Ctrl+C and SIGTERM into its own quit event, which
    # nothing reads here (Panda3D runs the loop): the process would not stop.
    os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")
    import pygame

    pygame.init()
    base = None
    if panda:
        from frontend3d.env import configure, driver_info

        configure("T1-0 sim trace", size=(640, 360), offscreen=offscreen)
        from direct.showbase.ShowBase import ShowBase

        base = ShowBase()
        driver = driver_info(base)

    from layout_prototypes import LAYOUTS_BY_NAME
    from map_renderer import MapRenderer
    from scenes import SceneManager

    manager = SceneManager(MapRenderer(), layout=LAYOUTS_BY_NAME["V5"], npc_traffic=True, rng_seed=SEED)
    manager.first_person = True
    manager.start_game("male")
    digest = hashlib.sha256()
    first = last = None
    phases = set()
    for frame in range(frames):
        keys = script(frame, pygame)
        manager.turn_view(FRAME_S, keys)
        manager.update(FRAME_S, keys)
        if base is not None:
            base.graphicsEngine.renderFrame()
        now = state(manager)
        digest.update(repr(now).encode())
        first = first or now
        last = now
        phases.update(phase for _, _, phase in now[4])
    result = {
        "frames": frames,
        "digest": digest.hexdigest(),
        "player_moved": first[1] != last[1],
        "npcs": len(last[4]),
        "phases": sorted(phases),
    }
    if base is not None:
        result["driver"] = driver["renderer"]
        base.destroy()
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--panda", action="store_true", help="draw a Panda3D window every frame")
    parser.add_argument("--offscreen", action="store_true", help="with --panda: draw to a buffer, no window")
    parser.add_argument("--frames", type=int, default=FRAMES)
    args = parser.parse_args()
    print(json.dumps(run(args.frames, args.panda, args.offscreen)))


if __name__ == "__main__":
    main()
