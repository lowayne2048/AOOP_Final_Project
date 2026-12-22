"""The game itself: the player on a floor of the big map (RF-4b: from
scenes.py).

``PlayScene`` (RF-4b.1: was RestroomScene, from when a restroom on its own
was a scene) is the player at play: walking, pushing and opening stall
doors, locking one, using the toilet, standing in line, and the messages
that follow. ``FloorScene`` (M1b, the only scene the game plays,
RF-2b) is a whole floor of the big map, its restrooms included: the stairs
up and down (M2), the eyes following the steps and the view tilting on a
staircase (M2a). SceneManager makes one per attempt and runs it.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

import pygame

from defecation import SIT_DROP_PX
from floor_plan import FLIGHT, MAP_FLOORS, STAIR_WALL, TREAD, FloorPlan, floor_plan
from fp_camera import FirstPersonCamera
from campus_ground import campus_ground
from game_map import GameMap, update_stall_doors
from map_data import FP_EYE_HEIGHT, FP_FLOOR_HEIGHT, FP_RISER, MapData
from no_cutting import NoCutting
from npc import NPC
from player import Player, held
from restroom_traffic import RestroomTraffic
from stall import Availability, LockState, ResultCode, Stall
from stall_manager import StallManager

if TYPE_CHECKING:
    from scenes import SceneManager
    from stall_lines import Guard

# M2a: on a staircase the eyes follow the steps this smoothly (s), and the
# view tilts by itself towards half the stairs' slope (the user: whoever
# climbs or goes down stairs looks along half their slope), facing up them
# up, down them down, at this pace; not for a while after the player has
# tilted it.
EYE_FOLLOW_S = 0.08
STAIR_PITCH_DEG = math.degrees(math.atan(0.5 * FP_RISER / TREAD))
AUTO_PITCH_DEG_S = 45.0
MANUAL_PITCH_HOLD_S = 1.5


class PlayScene:
    """The player at play among stalls, doors and NPCs (FloorScene's base)."""

    MESSAGE_DURATION = 2.0

    def __init__(
        self,
        manager: SceneManager,
        player: Player,
        restroom_map: MapData,
        stall_manager: StallManager | None = None,
    ) -> None:
        self.manager = manager
        self.player = player
        self.stall_manager = (
            stall_manager
            if stall_manager is not None
            else StallManager.from_map_data(restroom_map)
        )
        self.game_map = GameMap(restroom_map, self.stall_manager)
        self.interaction_message: str | None = None
        self.message_remaining = 0.0
        self.no_cutting = NoCutting()  # P2-5

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            # G4-5a: sitting, the left button pushes as E does
            if self.manager.defecation is not None:
                self.manager.push()
            return
        if event.type != pygame.KEYDOWN:
            return

        if event.key == pygame.K_e:
            # B6: E is the toilet only (inside a stall); G4-5a: it sits
            # down, then each one pushes.
            if self.manager.defecation is not None:
                self.manager.push()
                return
            own_stall = self.current_stall()
            if own_stall is not None:
                self._try_use_toilet(own_stall)
        elif event.key == pygame.K_k:
            # B6 (the user): K knocks, outside a stall only.
            if self.current_stall() is not None:
                return
            stall = self.nearby_stall()
            if stall is None:
                return
            result = stall.knock()
            self.manager.knocked_on(stall)  # G4-8
            if result.result_code is ResultCode.KNOCK_EMPTY:
                self._show_message("No response.")
            elif result.npc_reaction is not None:
                self._show_message(result.npc_reaction.message)
            else:
                self._show_message(result.message)
        elif event.key == pygame.K_l:
            own_stall = self.current_stall()
            if own_stall is None:
                return
            if own_stall.lock_state is LockState.LOCKED:
                own_stall.unlock_door()
                self._show_message("Unlocked.")
                return
            result = own_stall.lock_door()
            if result.result_code is ResultCode.DOOR_MUST_BE_CLOSED:
                self._show_message("Close the door first.")
            else:
                self._show_message("Locked.")
        elif event.key == pygame.K_f:
            # B6 (the user): P opens the door (G4-11: F, the left hand on the keys). Only from inside: the door swings inwards, so it is pulled open
            # from in here. From the aisle it is pushed by walking into it.
            stall = self.current_stall()
            if stall is None or stall is not self.nearby_stall():
                return
            if stall.availability is not Availability.AVAILABLE:
                return
            result = stall.pull_door()
            if result.result_code is ResultCode.DOOR_LOCKED:
                self._show_message("Unlock the door first (L).")

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        if not self.manager.playing:
            return
        npcs = self.manager.school.npcs_at(self.stall_manager.restroom_id)
        # R1c: the player can run in a restroom too.
        running = held(pressed_keys, pygame.K_LSHIFT) or held(pressed_keys, pygame.K_RSHIFT)
        if self.manager.defecation is not None:  # G4-5a: sitting, the way keys stand up
            if any(held(pressed_keys, key) for key in (pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d)):
                self.manager.stand_up()
            else:
                pressed_keys = dict.fromkeys((pygame.K_w, pygame.K_a, pygame.K_s, pygame.K_d), False)
        guards = [guard for traffic in self.traffics() for guard in traffic.guards(self.player.rect.center)]
        obstacles = [npc.rect for npc in npcs]
        self.player.update(
            dt,
            pressed_keys,
            self.game_map,
            running=running,
            obstacles=obstacles,
            facing_deg=self.player.yaw_deg if self.manager.first_person else None,
            guards=[(guard.wall, guard.away) for guard in guards],
        )
        self._no_cutting(guards, dt, obstacles)
        # P3-23: running into someone costs what running does.
        for line in self.manager.player_bumped([npcs[i] for i in self.player.bumped], running=running):
            self._show_message(line)
        self.manager.player_hit_wall(self.player.hit_wall, running=running)  # M1c-7b
        self._report_door_contacts()
        for message in self.manager.school.take_player_notices(self.stall_manager.restroom_id):
            self._show_message(message)
        elapsed = max(0.0, dt)
        update_stall_doors(
            self.game_map,
            elapsed,
            self.manager.school.npc_door_context(self.stall_manager.restroom_id),
            (self.player.rect,),
        )
        if self.interaction_message is not None:
            self.message_remaining = max(0.0, self.message_remaining - elapsed)
            if self.message_remaining == 0:
                self.interaction_message = None

    def _no_cutting(self, guards: Sequence[Guard], dt: float, obstacles: Sequence[pygame.Rect]) -> None:
        """P2-5: kept out of a doorway, the one ahead says so; cutting in
        ahead of them, the player is soon shoved aside (by a rough one, at a
        cost)."""
        line, rough = self.no_cutting.update(dt, self.player, guards, self.game_map, obstacles)
        if line is not None:
            self._show_message(line)
        if rough is not None:
            self.manager.player_shoved()

    def key_hint(self) -> str | None:
        """The keys the player may press here, as shown at the bottom of
        the screen (T1-2a: read by the 3D view too)."""
        stall = self.nearby_stall()
        own_stall = self.current_stall()
        if self.manager.defecation is not None:  # G4-5a
            return "  |  ".join(("E / Click: Push", "WASD: Stand Up"))
        if own_stall is not None:
            parts = []
            if own_stall.is_near_toilet(self.player.rect.center):
                parts.append("E: Sit Down")
            parts.append(
                "L: Unlock" if own_stall.lock_state is LockState.LOCKED else "L: Lock"
            )
            if stall is own_stall:
                parts.append("F: Open Door")
            return "  |  ".join(parts)
        if stall is not None:
            return "K: Knock"
        return None

    def fp_camera(self) -> FirstPersonCamera:
        """The first-person view from the player's eyes (R1b)."""
        return FirstPersonCamera(
            self.player.rect.center,
            self.player.yaw_deg,
            pitch_deg=self.player.pitch_deg,
        )

    def _report_door_contacts(self) -> None:
        """Say what happened when the player walked into a stall door."""
        for stall, result in self.player.door_contacts:
            code = result.result_code
            if code is ResultCode.DOOR_OPENED and stall.occupant is not None:
                self.manager.barged_in(stall.occupant)  # G4-8
            elif code is ResultCode.DOOR_OPENED and stall.clogged:
                self.manager.found_poop(stall)  # G5-3
            if code is ResultCode.DOOR_LOCKED:
                self._show_message("It's locked.")
            elif code is ResultCode.STALL_UNAVAILABLE:
                self._show_message("Out of order.")
            elif code is ResultCode.DOOR_OPENED and result.npc_reaction is not None:
                self._show_message(result.npc_reaction.message)

    def nearby_stall(self) -> Stall | None:
        return self.stall_manager.nearest_stall(self.player.rect.center)

    def current_stall(self) -> Stall | None:
        """The stall the player is standing inside, if any."""
        return self.stall_manager.stall_containing(self.player.rect.center)

    def traffics(self) -> list[RestroomTraffic]:
        """The NPC traffic of this restroom (M4-1: of every restroom on
        this floor of the big map); none without NPCs."""
        return self.manager.school.traffic_at(self.stall_manager.restroom_id)

    def is_here(self, npc: NPC) -> bool:
        """Whether ``npc`` is in this scene."""
        return self.manager.school.space_of(npc.location) == self.stall_manager.restroom_id

    def is_reserved_by_player(self, stall: Stall) -> bool:
        """Whether no NPC may take this stall because of the player.

        The player holds a stall they are inside, or are next in line for,
        or stand at the door of with nobody lined up ahead.
        """
        center = self.player.rect.center
        traffic = next(
            (traffic for traffic in self.traffics() if traffic.restroom_id == stall.restroom_id), None
        )
        if traffic is None:
            return stall.is_inside(center) or stall.is_near_interaction_point(center)
        return traffic.player_reserves(stall, center)

    def queue_place(self) -> int | None:
        """The player's place in a stall line (1 = next), if in one."""
        for traffic in self.traffics():
            place = traffic.player_place()
            if place is not None:
                return place[1] + 1
        return None

    USE_FAILURE_MESSAGES = {
        ResultCode.STALL_UNAVAILABLE: "This stall can't be used now.",
        ResultCode.STALL_OCCUPIED: "Someone is already in here!",
        ResultCode.DOOR_MUST_BE_CLOSED: "Close the door first.",
        ResultCode.DOOR_MUST_BE_LOCKED: "Lock the door first (L).",
        ResultCode.TOILET_CLOGGED: "The toilet is clogged.",  # B3-1
    }

    def _try_use_toilet(self, stall: Stall) -> None:
        result = stall.check_player_use(self.player.rect.center)
        if result.success or result.result_code is ResultCode.TOILET_CLOGGED:  # G4-8
            self.manager.tried_toilet(stall, not result.success)
        if result.success:
            self.manager.sit_down(stall)  # G4-5a: out only once it is all out
            return
        message = self.USE_FAILURE_MESSAGES.get(result.result_code)
        if message is not None:
            self._show_message(message)

    def _show_message(self, message: str) -> None:
        self.interaction_message = message
        self.message_remaining = self.MESSAGE_DURATION

class FloorScene(PlayScene):
    """M1b: a whole floor of the big map (floor_plan) in one scene: the
    classrooms, the hallway, both restrooms and the stairwells, walked in
    first person with no scene change. Stalls work as in a restroom (both
    restrooms' at once: one stall manager for the floor). frontend3d draws
    what the player sees. M4-1: every floor's restrooms have NPCs (floor_journey).

    M2a: every floor, one at a time: the stairs are walked (map_data.Step),
    the player as high as the step they stand on (``elevation``, px over
    the floor they are on), and on to the next floor up or down as they go
    past halfway: the floor's map, stalls and label change, nothing else.
    Over the top floor is the roof (floor_plan.ROOF), walked to up either
    staircase."""

    def __init__(
        self,
        manager: SceneManager,
        player: Player,
        plan: FloorPlan,
    ) -> None:
        stalls = StallManager(plan.location_id, plan.map.stalls, any_restroom=True)
        super().__init__(manager, player, plan.map, stalls)
        self.plans = {
            floor: plan if floor == plan.floor else floor_plan(floor) for floor in MAP_FLOORS
        }
        self.maps = {plan.floor: self.game_map}
        for floor, other in self.plans.items():
            if floor != plan.floor:
                manager_ = StallManager(other.location_id, other.map.stalls, any_restroom=True)
                self.maps[floor] = GameMap(other.map, manager_)
        # M1c-7b (the user): out of the ground floor, the whole campus.
        self.maps[min(MAP_FLOORS)].grounds = campus_ground()
        self.plan = plan
        self.elevation = 0.0
        self.eye_elevation = 0.0
        self._auto_pitch = False
        self._pitch_hold_s = 0.0

    @property
    def floor(self) -> int:
        return self.plan.floor

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        super().update(dt, pressed_keys)
        if not self.manager.playing:
            return
        uphill = self._follow_steps()
        follow = min(1.0, max(0.0, dt) / EYE_FOLLOW_S)
        self.eye_elevation += (self.elevation - self.eye_elevation) * follow
        self._tilt_on_stairs(dt, uphill)

    def fp_camera(self) -> FirstPersonCamera:
        camera = super().fp_camera()
        camera.eye_height = FP_EYE_HEIGHT + self.eye_elevation
        if self.manager.defecation is not None:  # G4-5a: sitting on the toilet
            camera.eye_height -= SIT_DROP_PX
        return camera

    # --- M2a: the stairs ------------------------------------------------------

    def _follow_steps(self) -> float | None:
        """Stand on the step under the player's middle: of those there,
        the one nearest how high they are now (so the landing halfway up
        and the one halfway down, one over the other, are told apart; each
        floor has both). On a landing, the floor of the flight on that side
        of the wall between the flights. Returns which way is up the flight
        they are on (a yaw), or None."""
        center = self.player.rect.center
        found = [
            (step.height, step.kind)
            for step in self.plan.map.steps
            if pygame.Rect(step.rect).collidepoint(center)
        ]
        if not found:
            self.elevation = 0.0
            return None
        height, kind = min(found, key=lambda entry: abs(entry[0] - self.elevation))
        half = FP_FLOOR_HEIGHT / 2
        if kind.startswith("landing"):
            # Halfway between two floors: the lower one's on the left (its
            # flight up), the upper one's on the right (its flight down).
            on_left = center[0] < self._wall_between_flights(center[0])
            if on_left and height <= -half:
                height += FP_FLOOR_HEIGHT
                self._change_floor(-1)
            elif not on_left and height >= half:
                height -= FP_FLOOR_HEIGHT
                self._change_floor(1)
        elif height > half:
            height -= FP_FLOOR_HEIGHT
            self._change_floor(1)
        elif height < -half:
            height += FP_FLOOR_HEIGHT
            self._change_floor(-1)
        self.elevation = height
        if kind.startswith("stair_up"):
            return -90.0  # up the left flight: towards the back
        if kind.startswith("stair_down"):
            return 90.0  # up the right flight: towards the hallway
        return None

    def _wall_between_flights(self, x: float) -> float:
        """The middle of the wall between the flights of the staircase
        nearest ``x``."""
        stairs = min(self.plan.stairwells, key=lambda r: abs(r[0] + r[2] / 2 - x))
        return stairs[0] + FLIGHT + STAIR_WALL / 2

    def _change_floor(self, offset: int) -> None:
        """Go on to the floor ``offset`` up (or down): its map and stalls,
        the player where they are; the eyes stay where they are."""
        floor = self.floor + offset
        self.plan = self.plans[floor]
        self.game_map = self.maps[floor]
        self.stall_manager = self.game_map.stall_manager
        self.manager.floor = floor
        self.eye_elevation -= offset * FP_FLOOR_HEIGHT

    def go_to_floor(self, floor: int) -> None:
        """G4-9: the developer tools: on ``floor`` at once (any floor, the
        roof too), standing on it, off any stairs, the eyes there too."""
        if floor != self.floor:
            self._change_floor(floor - self.floor)
        self.elevation = self.eye_elevation = 0.0
        self._auto_pitch, self._pitch_hold_s = False, 0.0

    def _tilt_on_stairs(self, dt: float, uphill: float | None) -> None:
        """Towards half the stairs' slope on a flight (more the more the
        player faces along it), back to level off it; not while the player
        has just tilted the view, and off the stairs only if it was the
        stairs that tilted it."""
        if self.manager.pitch_touched:
            self.manager.pitch_touched = False
            self._pitch_hold_s = MANUAL_PITCH_HOLD_S
            self._auto_pitch = False
        if self._pitch_hold_s > 0:
            self._pitch_hold_s = max(0.0, self._pitch_hold_s - max(0.0, dt))
            return
        if not self.manager.first_person_controls:
            return
        player = self.player
        if uphill is not None:
            facing = math.cos(math.radians(player.yaw_deg - uphill))
            target = STAIR_PITCH_DEG * facing
            self._auto_pitch = True
        elif self._auto_pitch:
            target = 0.0
        else:
            return
        step = AUTO_PITCH_DEG_S * max(0.0, dt)
        difference = target - player.pitch_deg
        player.pitch_deg += max(-step, min(step, difference))
        if uphill is None and player.pitch_deg == 0.0:
            self._auto_pitch = False
