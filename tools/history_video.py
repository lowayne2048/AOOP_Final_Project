"""Film a milestone for the presentation (docs/DEVELOPMENT_HISTORY.md).

Run inside a checkout of the milestone, with its own environment; the same
walk is made in both first-person milestones, frame for frame: from the
desk on 2F to the left restroom there, up the left stairs, and into the
one over it on 3F (the other gender's). The top-down milestone has no
classroom to walk in and its stairs are a timed change: there the walk
starts at the classroom's door, with its NPCs.

    python history_video.py topdown|pseudo3d|panda3d OUT.mp4 SHOTS_DIR --ffmpeg PATH

A shot is saved at each stop. Nothing is sped up; 30 of the 60 frames a
second are kept.
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
from collections import deque
from pathlib import Path

sys.path.insert(0, os.getcwd())
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame  # noqa: E402

DT = 1 / 60
SIZE = (1280, 720)
CELL = 10
TURN_DEG_S = 200.0
BREAK_FIRST_S = 35
HALLWAY_Y = 553
RESTROOM = (306, HALLWAY_Y)  # in the hallway, at the left restroom's door
INSIDE = [(400, 400), (400, 250)]  # past the screen; the middle of the room


class Keys(dict):
    def __getitem__(self, key):
        return self.get(key, False)


class NoWay(Exception):
    pass


def path(game_map, start, goal, people=()):
    """A walk a person fits through, kept off the walls and round
    ``people`` (breadth first)."""
    def free(cell, room=30):
        rect = pygame.Rect(0, 0, room, room)
        rect.center = (cell[0] * CELL, cell[1] * CELL)
        return not game_map.blocks(rect) and rect.inflate(-4, -4).collidelist(people) < 0

    near_room = 14 if not people else 26  # out from between the desks; off a corner
    first = (round(start[0] / CELL), round(start[1] / CELL))
    last = (round(goal[0] / CELL), round(goal[1] / CELL))
    came = {first: None}
    queue = deque([first])
    while queue and last not in came:
        x, y = queue.popleft()
        for step in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if step not in came and (free(step) or max(abs(step[0] - first[0]), abs(step[1] - first[1])) <= 4 and free(step, near_room)):
                came[step] = (x, y)
                queue.append(step)
    if last not in came:
        raise NoWay(f"no way from {start} to {goal}")
    cells = [last]
    while came[cells[-1]] is not None:
        cells.append(came[cells[-1]])
    cells.reverse()
    corners = [b for a, b, c in zip(cells, cells[1:], cells[2:]) if (b[0] - a[0], b[1] - a[1]) != (c[0] - b[0], c[1] - b[1])]
    return [(x * CELL, y * CELL) for x, y in corners] + [goal]


def turn(player, yaw, rate=TURN_DEG_S):
    """One frame towards ``yaw``, slowing down as it gets there."""
    off = (yaw - player.yaw_deg + 180) % 360 - 180
    step = min(rate, abs(off) * 7 + 12) * DT
    player.yaw_deg += max(-step, min(step, off))


def steps(player, way):
    """The held keys that go nearest to the map direction ``way`` (deg),
    whichever way the player looks: W, A, S, D or two of them."""
    side = round(((way - player.yaw_deg) % 360) / 45) % 8  # 0 ahead, 2 right
    return Keys({pygame.K_w: side in (7, 0, 1), pygame.K_d: side in (1, 2, 3),
                 pygame.K_s: side in (3, 4, 5), pygame.K_a: side in (5, 6, 7)})


def walk(manager, points, view=None):
    """Each frame's held keys along ``points``, looking where one goes, or
    where ``view(x)`` says (None: ahead). Walks on while turning a little."""
    player = manager.player
    for point in points:
        for _ in range(60 * 20):
            x, y = player.rect.center
            dx, dy = point[0] - x, point[1] - y
            away = math.hypot(dx, dy)
            if away < 8:
                break
            way = math.degrees(math.atan2(dy, dx))
            aside = view(x) if view is not None else None
            turn(player, way if aside is None else aside)
            off = abs((way - player.yaw_deg + 180) % 360 - 180)
            keys = steps(player, way) if view is not None or off < 50 else Keys()
            keys[pygame.K_LSHIFT] = away > 120
            yield keys
        else:
            raise SystemExit(f"stuck at {player.rect.center} on the way to {point}")


def sweep(manager, degrees, seconds):
    """Look round by ``degrees`` (left is negative) in one even move."""
    player = manager.player
    start = player.yaw_deg
    for frame in range(1, round(seconds * 60) + 1):
        t = frame / round(seconds * 60)
        player.yaw_deg = start + degrees * t * t * (3 - 2 * t)
        yield Keys()


def nod(manager, *pitches, seconds=0.9):
    """Look up and down, one even move to each of ``pitches``, then level."""
    player = manager.player
    for pitch in (*pitches, 0.0):
        start = player.pitch_deg
        for frame in range(1, round(seconds * 60) + 1):
            t = frame / round(seconds * 60)
            player.pitch_deg = start + (pitch - start) * t * t * (3 - 2 * t)
            yield Keys()


def face(manager, yaw):
    while abs((yaw - manager.player.yaw_deg + 180) % 360 - 180) > 0.5:
        turn(manager.player, yaw)
        yield Keys()


def tour(manager, shot):
    """The whole walk; ``shot(name)`` at each stop."""
    player = manager.player

    def go(*points, view=None):
        for point in points:
            yield from walk(manager, path(manager.current_scene.game_map, player.rect.center, point), view)

    def into_classrooms(x):
        """Running west: aside, through the windows and doors to the right."""
        return -135.0 if 760 < x < 2150 else None

    def still(seconds):
        for _ in range(round(seconds * 60)):
            yield Keys()

    yield from still(0.5)
    shot("classroom")
    yield from nod(manager, 28, -30)
    door = path(manager.current_scene.game_map, player.rect.center, (player.rect.centerx, HALLWAY_Y))
    yield from walk(manager, door)
    yield from go((player.rect.centerx, 600))
    yield from face(manager, 90)  # over the parapet
    yield from nod(manager, 25, -33)
    yield from go((player.rect.centerx - 60, HALLWAY_Y))
    yield from walk(manager, [RESTROOM], into_classrooms)

    # Men's: the stalls, then on round to the urinals, and out.
    yield from go(*INSIDE)
    yield from face(manager, -75)
    shot("restroom_2F_stalls")
    yield from sweep(manager, -115, 2.2)
    shot("restroom_2F_room")
    yield from go(RESTROOM)

    yield from go((51, HALLWAY_Y))
    yield from face(manager, -90)
    shot("stairs_up")
    yield from walk(manager, [(51, 215), (161, 215)])
    yield from face(manager, 90)
    shot("stairs_landing")
    yield from walk(manager, [(161, HALLWAY_Y)])
    if manager.floor != 3:
        raise SystemExit(f"on {manager.floor}F, not 3F")

    # Women's: the stalls, round to the basins, then into a stall.
    yield from go(RESTROOM)
    yield from go(*INSIDE)
    yield from face(manager, -75)
    shot("restroom_3F_stalls")
    yield from sweep(manager, -135, 2.4)
    shot("restroom_3F_room")
    stalls = manager.current_scene.stall_manager.stalls.values()
    stall = min((s for s in stalls if pygame.Rect(s._door_rect).centerx > 300 and pygame.Rect(s._door_rect).centerx < 560),
                key=lambda s: abs(pygame.Rect(s._door_rect).centerx - 440))
    front = pygame.Rect(stall._door_rect)
    yield from go((front.centerx, front.bottom + 115))
    yield from face(manager, -90)
    for _ in range(60 * 3):  # walking into the door pushes it open
        if player.rect.centery < front.top - 22:
            break
        yield Keys({pygame.K_w: True})
    shot("restroom_3F_stall_open")
    if abs(stall.door.angle_deg if hasattr(stall.door, "angle_deg") else 90) < 45:
        raise SystemExit("the stall's door did not open")
    yield from nod(manager, -30)
    yield from still(0.6)


def tour_topdown(manager, shot):
    """The same rooms, seen from above and walked with W, A, S, D."""
    player = manager.player

    def steer(x, y):
        dx, dy = x - player.rect.centerx, y - player.rect.centery
        return Keys({pygame.K_d: dx > 3, pygame.K_a: dx < -3, pygame.K_s: dy > 3, pygame.K_w: dy < -3,
                     pygame.K_LSHIFT: abs(dx) > 200})

    def go(*points, until=None):
        for x, y in points:
            for _ in range(60 * 25):
                if until is not None and until():
                    return
                if until is None and max(abs(x - player.rect.centerx), abs(y - player.rect.centery)) <= 4:
                    break
                yield steer(x, y)
            else:
                raise SystemExit(f"stuck at {player.rect.center} on the way to {(x, y)}")

    def round_people(goal):
        """There round whoever stands in the way, looking again each third
        of a second (and waiting while there is no way)."""
        scene = manager.current_scene
        for _ in range(3 * 40):
            if max(abs(goal[0] - player.rect.centerx), abs(goal[1] - player.rect.centery)) <= 12:
                return
            people = [npc.rect for npc in manager.school.npcs_at(scene.stall_manager.restroom_id)]
            try:
                points = path(scene.game_map, player.rect.center, goal, people)
            except NoWay:
                points = []
            for _ in range(20):
                while points and max(abs(points[0][0] - player.rect.centerx), abs(points[0][1] - player.rect.centery)) <= 4:
                    points.pop(0)
                yield steer(*points[0]) if points else Keys()
        raise SystemExit(f"stuck at {player.rect.center} on the way to {goal}")

    def wait(seconds):
        for _ in range(round(seconds * 60)):
            yield Keys()

    def enter(rect):
        """Walk onto ``rect`` until the place has changed."""
        scene = manager.current_scene
        yield from go(pygame.Rect(rect).center, until=lambda: manager.current_scene is not scene)
        while manager.in_transition:
            yield Keys()

    def room(name):
        doors = [door for door in manager.current_scene.game_map.data.doors if door.rect[0] < 1000]
        yield from go((pygame.Rect(doors[0].rect).centerx, 600))
        yield from enter(doors[0].rect)
        yield from round_people((225, 300))  # beside the lines, not in them
        yield from wait(4)
        shot(f"{name}_{doors[0].label.split()[0].strip("'s").lower()}")
        yield from wait(4)
        scene = manager.current_scene
        yield from round_people((350, 480))
        yield from go((370, 700), until=lambda: manager.current_scene is not scene)
        while manager.in_transition:
            yield Keys()

    for _ in range(BREAK_FIRST_S * 60):  # not filmed: the rooms fill up first
        yield None
    yield from wait(2.5)
    shot("hallway_classroom_door")
    yield from go((1900, 600))
    yield from room("restroom_2F")
    up = next(stairs for stairs in manager.current_scene.game_map.data.stairs if stairs.to_floor == 3 and stairs.rect[0] < 1000)
    yield from go((pygame.Rect(up.rect).centerx, 600))
    shot("stairs")
    yield from enter(up.rect)
    yield from room("restroom_3F")
    yield from wait(1)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("engine", choices=("topdown", "pseudo3d", "panda3d"))
    parser.add_argument("video", type=Path)
    parser.add_argument("shots", type=Path)
    parser.add_argument("--ffmpeg", required=True)
    args = parser.parse_args()
    args.shots.mkdir(parents=True, exist_ok=True)
    pygame.init()
    surface = pygame.Surface(SIZE)
    if args.engine == "topdown":
        from map_renderer import MapRenderer
        from scenes import SceneManager

        manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=7)
        manager.urgency_frozen = True
        manager.start_game("male")

        def draw():
            manager.render(surface)
    elif args.engine == "pseudo3d":
        from floor_plan import floor_plan
        from map_data import HOME_FLOOR
        from map_renderer import MapRenderer
        from scenes import SceneManager

        manager = SceneManager(MapRenderer(), npc_traffic=True, rng_seed=7, floor_plan=floor_plan(HOME_FLOOR))
        manager.urgency_frozen = manager.first_person = True
        manager.start_game("male")

        def draw():
            manager.render(surface)
    else:
        from proto3d.env import configure
        from proto3d.game3d import Frontend, new_game, use_sky

        configure("history", size=SIZE, offscreen=True)
        from direct.showbase.ShowBase import ShowBase

        from proto3d.camera3d import setup_lens
        from proto3d.lighting3d import Lighting

        manager = new_game(None, 7, "male")
        base = ShowBase()
        setup_lens(base.camLens, SIZE[0] / SIZE[1])
        use_sky(base)
        frontend = Frontend(manager, base.render, base.camera, Lighting(base.render))

        def draw():
            frontend._show(DT)
            base.graphicsEngine.renderFrame()
            base.graphicsEngine.renderFrame()
            image = base.win.getScreenshot()
            picture = pygame.image.frombuffer(bytes(image.getRamImageAs("RGB")), SIZE, "RGB")
            surface.blit(pygame.transform.flip(picture, False, True), (0, 0))

    ffmpeg = subprocess.Popen(
        [args.ffmpeg, "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "1280x720", "-r", "30",
         "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", "24", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
         str(args.video)],
        stdin=subprocess.PIPE,
    )

    def shot(name):
        draw()
        pygame.image.save(surface, str(args.shots / f"{args.engine}_{name}.png"))
        print(name, manager.floor, manager.player.rect.center)

    frames = filmed = 0
    walked = (tour_topdown if args.engine == "topdown" else tour)(manager, shot)
    for frames, keys in enumerate(walked, 1):
        manager.update(DT, keys or Keys())
        if keys is not None and frames % 2 == 0:
            filmed += 1
            draw()
            ffmpeg.stdin.write(pygame.image.tobytes(surface, "RGB"))
    ffmpeg.stdin.close()
    ffmpeg.wait()
    print(f"{filmed / 30:.1f} s, {args.video.stat().st_size / 1e6:.2f} MB")


if __name__ == "__main__":
    main()
