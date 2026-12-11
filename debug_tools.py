"""Developer tools (07T-2a): run the game slower, faster or a frame at a
time, and see what the NPCs are thinking.

Only on when the game is started with ``--debug`` (or ``--speed``); normal
play never touches any of this. The tools read the game's state and never
change it, except for pausing time and freezing the player's urgency.

Keys (number row; the game itself uses none of them):

    1  overlay on / off        4  slower
    2  pause / go on           5  faster
    3  one frame (paused)      6  freeze urgency on / off

In debug mode every update is one fixed 1/60 s frame, as in the tests;
going faster runs several of them per drawn frame. When the computer
cannot keep up, time runs slower rather than skipping.
"""

from __future__ import annotations

import itertools
import time
from typing import TYPE_CHECKING

import pygame

from fp_camera import FP_FOV_CHOICES, FP_HORIZON_CHOICES
from map_data import is_hallway
from npc_trip import TripPhase
from restroom_layout import NpcLayout
from stall_queue import PLAYER

if TYPE_CHECKING:
    from scenes import SceneManager

FRAME_S = 1 / 60


def _npc_layout(scene: object) -> NpcLayout | None:
    """The ways NPCs take in the restroom ``scene`` shows (R1d-2), if any."""
    game_map = getattr(scene, "game_map", None)
    return None if game_map is None else game_map.data.npc_layout
SPEEDS = (1, 2, 4, 8)
# Running behind, at most this many frames of catching up per drawn frame
# (for each step of speed); the rest of the lag is dropped.
MAX_CATCH_UP = 2

PHASE_LABELS = {
    TripPhase.TO_RESTROOM: "TRM",
    TripPhase.QUEUED: "QUE",
    TripPhase.TO_STALL: "STL",
    TripPhase.OPENING_DOOR: "OPN",
    TripPhase.ENTERING: "ENT",
    TripPhase.USING: "USE",
    TripPhase.OPENING_TO_LEAVE: "OPL",
    TripPhase.STEPPING_OUT: "OUT",
    TripPhase.TO_EXIT: "EXT",
    TripPhase.TO_CLASSROOM: "CLS",
}

_ROUTE = (70, 120, 230)
_DETOUR = (230, 140, 20)
_FOUND_WAY = (160, 40, 200)  # R1d-3c: a way found round someone (A*)
_QUEUE_SPACE = (200, 170, 60)  # R1d-3c: the room the lines take up
_BLOCKED = (220, 30, 30)
_LANE = (150, 150, 150)
_SPOT = (40, 160, 90)
_GAP = (230, 140, 20)
_TEXT = (20, 20, 20)
_PANEL = (255, 255, 255)


def _next(choices: tuple[float, ...], current: float) -> float:
    """The choice after ``current``, round to the first."""
    index = choices.index(current) if current in choices else -1
    return choices[(index + 1) % len(choices)]


class DebugClock:
    """How many fixed frames to run for each drawn frame."""

    def __init__(self, speed: int = 1) -> None:
        if speed not in SPEEDS:
            raise ValueError(f"speed must be one of {SPEEDS}")
        self.speed = speed
        self.paused = False
        self._step = False
        self._owed_s = 0.0

    def toggle_pause(self) -> None:
        self.paused = not self.paused
        self._owed_s = 0.0

    def step(self) -> None:
        """While paused: run one frame next time."""
        if self.paused:
            self._step = True

    def slower(self) -> None:
        self.speed = SPEEDS[max(0, SPEEDS.index(self.speed) - 1)]

    def faster(self) -> None:
        self.speed = SPEEDS[min(len(SPEEDS) - 1, SPEEDS.index(self.speed) + 1)]

    def frames(self, real_dt: float) -> int:
        """Frames to run now, ``real_dt`` seconds after the last call."""
        if self.paused:
            frames = 1 if self._step else 0
            self._step = False
            return frames
        self._owed_s += max(0.0, real_dt) * self.speed
        frames = int(self._owed_s / FRAME_S + 1e-9)
        limit = self.speed * MAX_CATCH_UP
        if frames > limit:
            frames = limit
            self._owed_s = 0.0
        else:
            self._owed_s -= frames * FRAME_S
        return frames


class DebugTools:
    """The debug keys and the overlay."""

    def __init__(self, *, seed: int | None = None, speed: int = 1) -> None:
        self.clock = DebugClock(speed)
        self.seed = seed
        self.overlay = True
        self.freeze_urgency = False
        self._font: pygame.font.Font | None = None
        # Drawn frames per second, smoothed (R1b).
        self.fps = 0.0
        self._last_draw: float | None = None

    def handle_key(self, key: int, manager: SceneManager) -> bool:
        """Act on a debug key; True if it was one (the game ignores it)."""
        if key == pygame.K_1:
            self.overlay = not self.overlay
        elif key == pygame.K_2:
            self.clock.toggle_pause()
        elif key == pygame.K_3:
            self.clock.step()
        elif key == pygame.K_4:
            self.clock.slower()
        elif key == pygame.K_5:
            self.clock.faster()
        elif key == pygame.K_6:
            self.freeze_urgency = not self.freeze_urgency
            manager.urgency_frozen = self.freeze_urgency
        elif key == pygame.K_7:
            manager.first_person = not manager.first_person
        elif key == pygame.K_8:
            manager.fp_fov_deg = _next(FP_FOV_CHOICES, manager.fp_fov_deg)
        elif key == pygame.K_9:
            manager.fp_horizon = _next(FP_HORIZON_CHOICES, manager.fp_horizon)
        else:
            return False
        return True

    # --- Drawing ------------------------------------------------------------

    def draw(self, surface: pygame.Surface, manager: SceneManager) -> None:
        now = time.perf_counter()
        if self._last_draw is not None and now > self._last_draw:
            current = 1 / (now - self._last_draw)
            self.fps = current if self.fps == 0 else self.fps * 0.9 + current * 0.1
        self._last_draw = now
        if not self.overlay:
            return
        if self._font is None:
            self._font = pygame.font.Font(None, 18)
        location = manager.player_location()
        scene = manager.current_scene
        if location is not None and hasattr(scene, "view_offset"):
            offset = pygame.Vector2(scene.view_offset())
            # R1d-1: a layout prototype has no NPC lanes (R1d-2: its map has
            # no npc_layout), but for V5 (R1d-3b: its own kind of ways).
            ways = None if is_hallway(location) else _npc_layout(scene)
            if ways is not None:
                self._draw_lanes(surface, ways, offset)
                self._draw_queue_space(surface, manager, location, offset)
                self._draw_lines(surface, manager, location, offset)
            self._draw_npcs(surface, manager, location, offset)
        self._draw_panel(surface, manager, location)

    def _draw_lanes(
        self, surface: pygame.Surface, ways: NpcLayout, offset: pygame.Vector2
    ) -> None:
        for points in ways.polylines():
            drawn = [pygame.Vector2(point) + offset for point in points]
            if len(drawn) == 2:
                pygame.draw.line(surface, _LANE, drawn[0], drawn[1], 1)
            else:
                pygame.draw.lines(surface, _LANE, False, drawn, 1)

    def _draw_queue_space(
        self,
        surface: pygame.Surface,
        manager: SceneManager,
        location: str,
        offset: pygame.Vector2,
    ) -> None:
        """R1d-3c (V5): the room the lines take up, dear for A* to cross."""
        space = getattr(manager.traffic.get(location), "queue_space", None)
        if space is None:
            return
        for rect in space.rects():
            pygame.draw.rect(surface, _QUEUE_SPACE, rect.move(offset), 1)

    def _draw_lines(
        self,
        surface: pygame.Surface,
        manager: SceneManager,
        location: str,
        offset: pygame.Vector2,
    ) -> None:
        traffic = manager.traffic.get(location)
        if traffic is None:
            return
        for queue in traffic.queues:
            for index in range(queue.capacity):
                point = pygame.Vector2(queue.spot(index)) + offset
                pygame.draw.circle(surface, _SPOT, point, 3, 1)
            gap = queue.gap_point()
            if gap is not None:
                pygame.draw.circle(surface, _GAP, pygame.Vector2(gap) + offset, 8, 2)

    def _draw_npcs(
        self,
        surface: pygame.Surface,
        manager: SceneManager,
        location: str,
        offset: pygame.Vector2,
    ) -> None:
        assert self._font is not None
        player = manager.player
        # Labels already drawn: a new one moves up until clear of them.
        labels: list[pygame.Rect] = []
        for traffic in manager.traffic.values():
            for trip in traffic.trips:
                npc = trip.npc
                if npc.location != location:
                    continue
                walker = trip.walker
                here = pygame.Vector2(npc.position) + offset
                points = [here]
                for detour_point in walker.detour:
                    points.append(pygame.Vector2(detour_point) + offset)
                if len(points) > 1:
                    pygame.draw.lines(surface, _DETOUR, False, points, 2)
                route = [points[-1]] + [
                    pygame.Vector2(point) + offset for point in walker.waypoints
                ]
                if len(route) > 1:
                    # R1d-3c: a way found round someone (A*) stands out.
                    found = getattr(walker, "on_found_way", False)
                    pygame.draw.lines(
                        surface, _FOUND_WAY if found else _ROUTE, False, route, 2 if found else 1
                    )
                blocker = walker.blocked_by
                if blocker is not None:
                    if blocker is PLAYER and player is not None:
                        target = pygame.Vector2(player.rect.center) + offset
                    else:
                        target = pygame.Vector2(blocker.position) + offset
                    pygame.draw.line(surface, _BLOCKED, here, target, 2)
                if walker.passing_through:
                    pygame.draw.rect(surface, _BLOCKED, npc.rect.move(offset), 2)
                label = f"{npc.npc_id.rsplit('-', 1)[-1]} {PHASE_LABELS[trip.phase]}"
                if walker.blocked_by is not None:
                    label += f" {walker.blocked_s:.1f}s"
                text = self._font.render(label, True, _TEXT)
                rect = npc.rect.move(offset)
                spot = text.get_rect(midbottom=(rect.centerx, rect.top - 1))
                while spot.collidelist(labels) != -1:
                    spot.move_ip(0, -spot.height)
                labels.append(spot)
                surface.blit(text, spot)

    def _draw_panel(
        self, surface: pygame.Surface, manager: SceneManager, location: str | None
    ) -> None:
        assert self._font is not None
        npcs = [npc for npc in manager.all_npcs() if npc.location == location]
        overlaps = sum(
            1
            for a, b in itertools.combinations(npcs, 2)
            if a.rect.colliderect(b.rect)
        )
        passes = sum(traffic.pass_throughs for traffic in manager.traffic.values())
        elapsed = manager.attempt.elapsed_s if manager.attempt is not None else 0.0
        clock = self.clock
        lines = [
            f"DEBUG  t={elapsed:6.1f}s  x{clock.speed}"
            + ("  PAUSED" if clock.paused else ""),
            f"seed={self.seed}  place={location}",
            f"overlaps now={overlaps}  pass-throughs={passes}",
            "urgency FROZEN" if self.freeze_urgency else "urgency running",
            "1 overlay 2 pause 3 step 4/5 speed 6 urgency 7 first person 8 fov 9 horizon",
        ]
        if manager.first_person:
            renderer = manager.fp_renderer
            drawn = renderer.last_draw_ms if renderer is not None else 0.0
            yaw = manager.player.yaw_deg if manager.player is not None else 0.0
            pitch = manager.player.pitch_deg if manager.player is not None else 0.0
            lines.insert(
                -1,
                f"first person  yaw={yaw:6.1f}  pitch={pitch:5.1f}  fov={manager.fp_fov_deg:.0f}  "
                f"horizon={manager.fp_horizon:.2f}  fps={self.fps:5.1f}  view {drawn:4.1f} ms",
            )
        if manager.scenario is not None:
            lines.insert(0, f"scenario: {manager.scenario.name}")
        width = max(self._font.size(line)[0] for line in lines) + 12
        # Bottom left: the urgency bar is top left, the floor top right.
        height = 18 * len(lines) + 8
        panel = pygame.Rect(8, surface.get_height() - height - 8, width, height)
        pygame.draw.rect(surface, _PANEL, panel)
        pygame.draw.rect(surface, _TEXT, panel, 1)
        for row, line in enumerate(lines):
            surface.blit(
                self._font.render(line, True, _TEXT),
                (panel.x + 6, panel.y + 4 + 18 * row),
            )
