from __future__ import annotations

import math
from collections.abc import Sequence
from enum import Enum, auto
from functools import partial
from random import Random

import pygame

from behavior import EatingBehavior, NormalUseBehavior, SmokingBehavior
from camera import Camera
from classmates import classmates
from classroom_ways import FloorGround, FloorWays
from collision import Bodies
from fp_camera import FP_PITCH_LIMIT_DEG, FirstPersonCamera
from game_session import Attempt, CharacterSession, FailureReason
from game_map import GameMap
from layout_prototypes import RUN_SPEED as LAYOUT_RUN_SPEED
from layout_prototypes import BODIES as LAYOUT_BODIES
from layout_prototypes import WALK_SPEED as LAYOUT_WALK_SPEED
from layout_prototypes import SPEED_SCALE as LAYOUT_SPEED_SCALE
from layout_prototypes import LayoutPrototype
from floor_plan import FLIGHT, MAP_FLOORS, STAIR_WALL, TREAD, FloorPlan, floor_plan
from floor_traffic import DoorTurns, FloorTraffic
from hud import (
    GameOverAction,
    GameOverPanel,
    GiveUpAction,
    PauseMenu,
    PauseMenuAction,
    SuccessPanel,
    UrgencyHUD,
)
from map_data import (
    FLOORS,
    FP_EYE_HEIGHT,
    FP_FLOOR_HEIGHT,
    FP_RISER,
    HALLWAY_MAP,
    HALLWAY_MAPS,
    HOME_FLOOR,
    RESTROOM_KINDS,
    RESTROOM_MAPS,
    MapData,
    PLAYER_SIZE,
    RESTROOM_VIEW_SIZE,
    SCREEN_SIZE,
    Door,
    StairEntrance,
    classroom_spawn,
    floor_label,
    hallway_id,
    restroom_id,
    floor_of,
    restroom_kind,
)
from map_renderer import MapRenderer
from npc import NPC, MaleDelinquentStudent, MaleNormalStudent
from npc_walker import STILL_SPEED
from restroom_layout import TailJoinLayout
from restroom_traffic import RestroomTraffic
from scenarios import Scenario, ScenarioRun
from tail_join_traffic import PLAYER_SPOT_RADIUS, TailJoinTraffic
from traffic_settings import traffic_settings
from player import Player
from player_sight import sees
from stall import Availability, DoorState, LockState, ResultCode, Stall
from stall_manager import StallManager
from transition import FadeTransition, StairTransition, Transition
from urgency import Activity, UrgencySystem


class GameState(Enum):
    START = auto()
    PLAYING = auto()
    PAUSED = auto()
    RESTART_CONFIRM = auto()
    GAME_OVER = auto()
    SUCCESS = auto()


# R1b, R1c: how fast the arrow keys turn the first-person view.
FP_TURN_DEG_S = 150.0
# R1c: dragging with the left button turns this much per px across; one
# move bigger than FP_DRAG_MAX_REL_PX is a glitch of the pointer (seen under
# WSLg) and is ignored.
FP_DRAG_DEG_PER_PX = 0.25
FP_DRAG_MAX_REL_PX = 150
# M1a: the up and down arrow keys tilt the view this fast (dragging up and
# down tilts it FP_DRAG_DEG_PER_PX per px, as across turns it).
FP_PITCH_DEG_S = 90.0
# M1b: at the start, facing the blackboard (M1b.1: on a classroom's right
# wall: the windows on the left, the doors on the right).
FLOOR_START_YAW_DEG = 0.0
# M2a: on a staircase the eyes follow the steps this smoothly (s), and the
# view tilts by itself towards half the stairs' slope (the user: whoever
# climbs or goes down stairs looks along half their slope), facing up them
# up, down them down, at this pace; not for a while after the player has
# tilted it.
EYE_FOLLOW_S = 0.08
STAIR_PITCH_DEG = math.degrees(math.atan(0.5 * FP_RISER / TREAD))
AUTO_PITCH_DEG_S = 45.0
MANUAL_PITCH_HOLD_S = 1.5
# R1b: the top-down map in a corner of the first-person view.


def _held(pressed_keys: Sequence[bool], key: int) -> bool:
    """Whether ``key`` is held. A key the mapping does not list is not held
    (tests pass a dict of only the keys they use)."""
    try:
        return bool(pressed_keys[key])
    except (KeyError, IndexError):
        return False


class SceneManager:
    GAME_OVER_DURATION = 5.0
    # 07C-3: after saying something about being walked into, an NPC lets
    # the player bump it again this long before it says anything more.
    BUMP_COOLDOWN_S = 1.5
    # 07C-3: how long the player reels after walking into an NPC.
    BUMP_STAGGER_S = 0.3

    # Every restroom on every floor (07A-1).
    RESTROOM_MAPS = RESTROOM_MAPS

    def __init__(
        self,
        renderer: MapRenderer,
        *,
        debug_stalls: bool = False,
        npc_traffic: bool = False,
        rng_seed: int | None = None,
        scenario: Scenario | None = None,
        layout: LayoutPrototype | None = None,
        floor_plan: FloorPlan | None = None,
    ) -> None:
        self.renderer = renderer
        # M1b: a whole floor of the big map to play on instead of the
        # hallway and restrooms (M4: with NPCs of its own); the player
        # starts at their desk.
        self.floor_plan = floor_plan
        self.debug_stalls = debug_stalls
        # R1d-1: a candidate layout standing in for the player's men's
        # restroom, with no NPCs in it; the player starts inside.
        self.layout = layout
        # The player's speeds before entering a layout prototype.
        self._speeds_outside: tuple[float, float] | None = None
        if layout is not None:
            self.RESTROOM_MAPS = {**RESTROOM_MAPS, layout.room_id: layout.map}
        # 07T-2b: a scenario to set up at the start of every attempt (it
        # brings its own NPCs, so the traffic runs).
        self.scenario = scenario
        self.scenario_run: ScenarioRun | None = None
        # Debug scenarios stay fixed, so random NPC traffic is off with them.
        self.npc_traffic = (npc_traffic or scenario is not None) and not debug_stalls
        self.rng = Random(rng_seed)
        self.stall_managers: dict[str, StallManager] = {}
        self.traffic: dict[str, RestroomTraffic] = {}
        # Collision maps of restrooms not on screen, to settle their doors.
        self._restroom_game_maps: dict[str, GameMap] = {}
        # M4-1: on the big map, the floor each hallway and restroom is on
        # (one map, where everyone is in everyone's way).
        self._spaces: dict[str, str] = {}
        # M4-4: each floor's classrooms and who sits there (the big map).
        self.floor_ways: dict[int, FloorWays] = {}
        # M4-2: what is in the way in each floor's hallway and classrooms.
        self._grounds: dict[str, FloorGround] = {}
        self.hud = UrgencyHUD()
        self.pause_menu = PauseMenu()
        self.game_over_panel = GameOverPanel()
        self.success_panel = SuccessPanel()
        self.state = GameState.START
        self.character_session: CharacterSession | None = None
        self.attempt: Attempt | None = None
        self.failure_reason: FailureReason | None = None
        self.game_over_remaining = 0.0
        self.mouse_position = (-1, -1)
        self.urgency: UrgencySystem | None = None
        # M2a: set when the player tilts the view (FloorScene reads it).
        self.pitch_touched = False
        self.player: Player | None = None
        # One hallway per floor (07A-1); hallway_scene is the one on the
        # player's floor.
        self.hallway_scenes: dict[int, HallwayScene] = {}
        self.hallway_scene: HallwayScene | None = None
        self.floor = HOME_FLOOR
        self.return_position: pygame.Vector2 | None = None
        # 07C-3: NPCs the player is walking into, and who spoke lately.
        self._bumping: set[NPC] = set()
        self._bump_cooldowns: dict[NPC, float] = {}
        # A scene change in progress; the player cannot act meanwhile.
        self.transition: Transition | None = None
        # 07T-2a, debug only: the player's urgency stands still.
        self.urgency_frozen = False
        # 07B-3a.2: how long the player has stood where they are (NPCs wait
        # for, rather than go round, someone who just stopped).
        self.player_still_s = 0.0
        # The player is seen in first person (frontend3d draws it; render()
        # is the top-down view): moved the way they face (Player.yaw_deg).
        self.first_person = False
        self.current_scene: StartScene | HallwayScene | RestroomScene = StartScene(self)

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if (
            event.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP, pygame.MOUSEMOTION)
            and logical_mouse_position is not None
        ):
            self.mouse_position = logical_mouse_position

        if event.type == pygame.MOUSEMOTION:
            # R1c: dragging with the left button turns the first-person view;
            # M1a: up and down, it looks up and down (drag up, look up).
            if event.buttons[0] and max(abs(event.rel[0]), abs(event.rel[1])) <= FP_DRAG_MAX_REL_PX:
                self._turn(event.rel[0] * FP_DRAG_DEG_PER_PX)
                self._tilt(-event.rel[1] * FP_DRAG_DEG_PER_PX)
            return

        if event.type == pygame.KEYDOWN:
            if self.state is GameState.PLAYING and event.key == pygame.K_ESCAPE:
                self.state = GameState.PAUSED
                return
            if self.state is GameState.PLAYING and event.key == pygame.K_r:
                return
            if self.state is GameState.PAUSED and event.key == pygame.K_ESCAPE:
                self.state = GameState.PLAYING
                return
            if self.state is GameState.RESTART_CONFIRM:
                if event.key == pygame.K_ESCAPE:
                    self.state = GameState.PAUSED
                elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                    self.finish_attempt(FailureReason.GIVE_UP)
                return
            if self.state in (GameState.GAME_OVER, GameState.SUCCESS):
                if event.key == pygame.K_r:
                    self.retry_current_character()
                elif event.key == pygame.K_ESCAPE:
                    self.change_character()
                return

        if self.state is GameState.PAUSED:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                action = self.pause_menu.action_at(
                    self._event_logical_position(event, logical_mouse_position)
                )
                if action is PauseMenuAction.RESUME:
                    self.state = GameState.PLAYING
                elif action is PauseMenuAction.RESTART:
                    self.state = GameState.RESTART_CONFIRM
            return

        if self.state is GameState.RESTART_CONFIRM:
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                action = self.pause_menu.give_up_action_at(
                    self._event_logical_position(event, logical_mouse_position)
                )
                if action is GiveUpAction.CANCEL:
                    self.state = GameState.PAUSED
                elif action is GiveUpAction.GIVE_UP:
                    self.finish_attempt(FailureReason.GIVE_UP)
            return

        if self.state in (GameState.GAME_OVER, GameState.SUCCESS):
            panel = (
                self.success_panel
                if self.state is GameState.SUCCESS
                else self.game_over_panel
            )
            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                action = panel.action_at(
                    self._event_logical_position(event, logical_mouse_position)
                )
                if action is GameOverAction.RETRY:
                    self.retry_current_character()
                elif action is GameOverAction.CHANGE_CHARACTER:
                    self.change_character()
            return

        if self.in_transition:
            return
        self.current_scene.handle_event(event, logical_mouse_position)

    def update(
        self,
        dt: float,
        pressed_keys: Sequence[bool],
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if logical_mouse_position is not None:
            self.mouse_position = logical_mouse_position

        if self.state is GameState.GAME_OVER:
            if not self.game_over_panel.is_over_interactive_area(self.mouse_position):
                self.game_over_remaining = max(0.0, self.game_over_remaining - max(0.0, dt))
            if self.game_over_remaining <= 1e-9:
                self.game_over_remaining = 0.0
                self.retry_current_character()
            return

        if (
            self.state is not GameState.PLAYING
            or self.player is None
            or self.urgency is None
        ):
            return

        if self.attempt is not None and dt > 0:
            self.attempt.elapsed_s += dt
            if self.scenario_run is not None:
                self.scenario_run.update(self.attempt.elapsed_s)
        self._cool_down_bumps(dt)
        previous_position = self.player.position.copy()
        climbing = isinstance(self.transition, StairTransition)
        if self.transition is not None:
            self.transition.update(dt)
            if self.transition.done:
                self.transition = None
        self.current_scene.update(dt, pressed_keys)
        distance = self.player.position.distance_to(previous_position)
        actual_speed = distance / dt if dt > 0 else 0.0
        if actual_speed < STILL_SPEED:
            self.player_still_s += max(0.0, dt)
        else:
            self.player_still_s = 0.0
        activity = self._activity_for_speed(actual_speed)
        if climbing:
            # On the stairs the player climbs at walking pace, whatever the
            # jump between floors looks like.
            activity = Activity.STAIRS
            actual_speed = self.urgency.settings.walking_speed
        self._update_restrooms(dt)
        if self.urgency_frozen:
            return
        self.urgency.update_values(dt, activity, actual_speed)
        if self.urgency.check_failure():
            self.finish_attempt(FailureReason.URGENCY)

    def render(self, surface: pygame.Surface) -> None:
        self.current_scene.render(surface)
        if self.transition is not None:
            self.transition.draw(surface)
        if self.urgency is not None:
            self.hud.draw(surface, self.urgency)
            self.hud.draw_floor(surface, floor_label(self.floor))
        if self.state is GameState.PAUSED:
            self.pause_menu.draw(surface)
        elif self.state is GameState.RESTART_CONFIRM:
            self.pause_menu.draw(surface)
            self.pause_menu.draw_give_up_confirmation(surface)
        elif self.state is GameState.GAME_OVER:
            if self.character_session is not None and self.failure_reason is not None:
                self.game_over_panel.draw(
                    surface,
                    self.character_session,
                    self.failure_reason,
                    self.game_over_remaining,
                    self.GAME_OVER_DURATION,
                )
        elif self.state is GameState.SUCCESS:
            if self.character_session is not None and self.attempt is not None:
                self.success_panel.draw(
                    surface,
                    self.character_session,
                    self.attempt,
                )

    @property
    def first_person_controls(self) -> bool:
        """Whether the player is seen and moved in first person (R1c): only
        in a restroom, the hallway has no first-person view yet."""
        return self.first_person and isinstance(self.current_scene, RestroomScene)

    def turn_view(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        """Turn with the arrow keys (R1c). Called once per drawn frame with
        real time, apart from the game's update, so the view also turns
        while the debug clock is paused."""
        if not self.first_person_controls:
            return
        turn = _held(pressed_keys, pygame.K_RIGHT) - _held(pressed_keys, pygame.K_LEFT)
        if turn:
            self._turn(turn * FP_TURN_DEG_S * max(0.0, dt))
        tilt = _held(pressed_keys, pygame.K_UP) - _held(pressed_keys, pygame.K_DOWN)
        if tilt:
            self._tilt(tilt * FP_PITCH_DEG_S * max(0.0, dt))

    def _turn(self, degrees: float) -> None:
        if (
            not self.first_person_controls
            or self.state is not GameState.PLAYING
            or self.transition is not None
            or self.player is None
        ):
            return
        self.player.yaw_deg = (self.player.yaw_deg + degrees + 180.0) % 360.0 - 180.0

    def _tilt(self, degrees: float) -> None:
        """M1a: look up (positive) or down, as far as FP_PITCH_LIMIT_DEG."""
        if (
            not degrees
            or not self.first_person_controls
            or self.state is not GameState.PLAYING
            or self.transition is not None
            or self.player is None
        ):
            return
        pitch = self.player.pitch_deg + degrees
        self.player.pitch_deg = max(-FP_PITCH_LIMIT_DEG, min(FP_PITCH_LIMIT_DEG, pitch))
        self.pitch_touched = True  # M2a: the stairs leave the view alone a while

    def start_new_character(self, gender: str) -> None:
        if gender not in ("male", "female"):
            raise ValueError(f"Unsupported character gender: {gender}")

        # 07A-2: the middle classrooms, so the stairs to the restroom on
        # another floor are about as far as the one on this floor.
        class_number = 4 if gender == "male" else 3
        self.character_session = CharacterSession(gender, class_number)
        self.attempt = None
        self.start_new_attempt()

    def start_new_attempt(self) -> None:
        if self.character_session is None:
            raise RuntimeError("Cannot start an attempt without a character session")
        if self.attempt is not None and self.attempt.active:
            raise RuntimeError("Cannot replace an active attempt")

        self.stall_managers.clear()
        self.traffic.clear()
        self._restroom_game_maps.clear()
        self._spaces.clear()
        self._grounds.clear()
        self.character_session.attempts_started += 1
        self.attempt = Attempt(self.character_session.attempts_started)
        self.urgency = UrgencySystem()
        gender = self.character_session.gender
        class_number = self.character_session.class_number
        player = Player(*classroom_spawn(class_number))
        player.gender = gender
        player.class_number = class_number
        player.classroom = f"{class_number}班"
        player.color = (55, 105, 190) if gender == "male" else (190, 75, 125)
        self.player = player
        self.floor = HOME_FLOOR
        self.hallway_scenes = {
            floor: HallwayScene(self, player, self.renderer, floor) for floor in FLOORS
        }
        self.hallway_scene = self.hallway_scenes[self.floor]
        self.current_scene = self.hallway_scene
        self.return_position = None
        self.transition = None
        self._bumping = set()
        self._bump_cooldowns = {}
        self.player_still_s = 0.0
        if self.npc_traffic and self.floor_plan is None:
            self._start_npc_traffic(
                populate=self.scenario is None or self.scenario.background
            )
        self.failure_reason = None
        self.game_over_remaining = 0.0
        self.mouse_position = (-1, -1)
        self.state = GameState.PLAYING
        self.scenario_run = None
        if self.scenario is not None:
            self.scenario_run = ScenarioRun(self.scenario, self)
            self.scenario_run.set_up()
        if self.layout is not None:
            self.enter_restroom_directly(self.layout.room_id)
        if self.floor_plan is not None:
            self._start_at_desk(self.floor_plan)
            if self.npc_traffic:
                self._start_floor_traffic()

    def _start_at_desk(self, plan: FloorPlan) -> None:
        """M1b: at the player's desk on a floor of the big map, facing the
        blackboard, at real speeds and with a person's body (as in the
        layout prototypes)."""
        player = self.player
        assert player is not None and player.class_number is not None
        self.floor = plan.floor
        self.current_scene = FloorScene(self, player, self.renderer, plan)
        player.speed, player.run_speed = LAYOUT_WALK_SPEED, LAYOUT_RUN_SPEED
        player.yaw_deg = FLOOR_START_YAW_DEG
        player.pitch_deg = 0.0
        player.set_body(None)
        seat_x, seat_y = plan.player_seat(player.class_number)
        player.position.update(seat_x - player.width / 2, seat_y - player.height / 2)
        player.set_body(LAYOUT_BODIES[player.gender or "male"])

    def start_game(self, gender: str) -> None:
        self.start_new_character(gender)

    def finish_attempt(self, reason: FailureReason) -> bool:
        if (
            self.character_session is None
            or self.attempt is None
            or not self.attempt.active
        ):
            return False

        self.attempt.active = False
        self.attempt.failure_reason = reason
        self.character_session.failures += 1
        self.failure_reason = reason
        self.game_over_remaining = self.GAME_OVER_DURATION
        self.state = GameState.GAME_OVER
        return True

    def complete_attempt(self) -> bool:
        """End the active attempt as a success (the player used a toilet)."""
        if (
            self.state is not GameState.PLAYING
            or self.character_session is None
            or self.attempt is None
            or not self.attempt.active
        ):
            return False

        self.attempt.active = False
        self.attempt.succeeded = True
        self.attempt.final_urgency = (
            self.urgency.total_urgency if self.urgency is not None else None
        )
        self.character_session.successes += 1
        self.state = GameState.SUCCESS
        return True

    def retry_current_character(self) -> None:
        if (
            self.state not in (GameState.GAME_OVER, GameState.SUCCESS)
            or self.character_session is None
        ):
            return
        self.start_new_attempt()

    def change_character(self) -> None:
        self.stall_managers.clear()
        self.traffic.clear()
        self._restroom_game_maps.clear()
        self._spaces.clear()
        self._grounds.clear()
        self.character_session = None
        self.attempt = None
        self.failure_reason = None
        self.game_over_remaining = 0.0
        self.player = None
        self.hallway_scenes = {}
        self.hallway_scene = None
        self.floor = HOME_FLOOR
        self.return_position = None
        self.transition = None
        self.urgency = None
        self.mouse_position = (-1, -1)
        self.current_scene = StartScene(self)
        self.state = GameState.START

    @staticmethod
    def _event_logical_position(
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None,
    ) -> tuple[int, int]:
        if logical_mouse_position is not None:
            return logical_mouse_position
        return event.pos

    def _activity_for_speed(self, actual_speed: float) -> Activity:
        if actual_speed <= 0:
            return Activity.IDLE
        if (
            self.urgency is not None
            and actual_speed <= self.urgency.settings.walking_speed
        ):
            return Activity.WALKING
        return Activity.RUNNING

    @property
    def in_transition(self) -> bool:
        return self.transition is not None

    def walk_into_restroom(self, door: Door) -> None:
        """The player walked into a hallway restroom door."""
        if self.transition is None:
            self.transition = FadeTransition(lambda: self.enter_restroom(door))

    def walk_out_of_restroom(self) -> None:
        """The player walked into the restroom exit."""
        if self.transition is None:
            self.transition = FadeTransition(self.return_to_hallway)

    def walk_onto_stairs(self, entrance: StairEntrance) -> None:
        """The player walked into a way onto the stairs."""
        if self.transition is None:
            self.transition = StairTransition(
                lambda: self.change_floor(entrance),
                floor_label(entrance.from_floor),
                floor_label(entrance.to_floor),
            )

    def change_floor(self, entrance: StairEntrance) -> None:
        """Arrive at the other end of the stairs."""
        if self.player is None or entrance.to_floor not in self.hallway_scenes:
            return
        self.player.position.update(entrance.arrival)
        self.floor = entrance.to_floor
        self.hallway_scene = self.hallway_scenes[self.floor]
        self.hallway_scene.camera.center_on(self.player.rect.centerx)
        self.current_scene = self.hallway_scene

    def enter_restroom_directly(self, room_id: str) -> None:
        """Into a restroom on the player's floor at once, as if through its
        hallway door, with no transition (07T-2b: scenarios)."""
        assert self.hallway_scene is not None
        door = next(
            door for door in self.hallway_scene.game_map.data.doors
            if door.destination == room_id
        )
        self.enter_restroom(door)

    def enter_restroom(self, door: Door) -> None:
        if self.player is None or self.hallway_scene is None:
            return
        self.return_position = hallway_arrival_point(door, self.player.rect.size)
        try:
            restroom_map = self.RESTROOM_MAPS[door.destination]
        except KeyError:
            raise ValueError(f"Unsupported restroom destination: {door.destination}") from None
        # A layout prototype has its own entrance (the hallway door's spawn
        # is the real restroom's).
        spawn = restroom_map.spawn if self.is_layout_room(door.destination) else door.spawn
        self.player.set_body(None)  # spawns are for the square body
        self.player.position.update(spawn)
        if self.is_layout_room(door.destination):
            # R1d-1.1: real walking and running speeds in a prototype only.
            self._speeds_outside = (self.player.speed, self.player.run_speed)
            self.player.speed, self.player.run_speed = LAYOUT_WALK_SPEED, LAYOUT_RUN_SPEED
        self.player.yaw_deg = door.arrival_yaw_deg
        self.player.pitch_deg = 0.0  # M1a: walking in, looking ahead
        if self.is_layout_room(door.destination):
            # R1d-1.4: and a body the shape of a person.
            self.player.set_body(LAYOUT_BODIES[self.player.gender or "male"])
        stall_manager = self._stall_manager_for(restroom_map)
        self.current_scene = RestroomScene(
            self,
            self.player,
            self.renderer,
            restroom_map,
            stall_manager,
        )

    def is_layout_room(self, location: str | None) -> bool:
        return self.layout is not None and location == self.layout.room_id

    def return_to_hallway(self) -> None:
        if self.player is None or self.hallway_scene is None:
            return
        if self._speeds_outside is not None:
            self.player.speed, self.player.run_speed = self._speeds_outside
            self._speeds_outside = None
        self.player.set_body(None)
        if self.return_position is not None:
            self.player.position.update(self.return_position)
        self.current_scene = self.hallway_scene

    def _stall_manager_for(self, restroom_map: MapData) -> StallManager:
        restroom_id = restroom_map.stalls[0].restroom_id
        stall_manager = self.stall_managers.get(restroom_id)
        if stall_manager is not None:
            return stall_manager

        stall_manager = StallManager.from_map_data(restroom_map)
        if self.debug_stalls:
            self._seed_debug_stalls(stall_manager)
        self.stall_managers[restroom_id] = stall_manager
        return stall_manager

    def _start_npc_traffic(self, *, populate: bool = True) -> None:
        # The player's floor first, so its NPCs draw the same random numbers
        # as when it was the only floor.
        floors = (HOME_FLOOR, *(floor for floor in FLOORS if floor != HOME_FLOOR))
        for floor in floors:
            for kind in RESTROOM_KINDS:
                self._start_traffic_for(
                    self.RESTROOM_MAPS[restroom_id(kind, floor)], populate=populate
                )

    def _start_traffic_for(self, restroom_map: MapData, *, populate: bool = True) -> None:
        """The NPC traffic of one restroom; ``populate`` False (07T-2b, a
        scenario without background traffic) leaves its stalls empty."""
        # Drawn first, so a layout prototype leaves the other restrooms'
        # random numbers as they were.
        seed = self.rng.randrange(2**32)
        layout_room = self.is_layout_room(restroom_map.stalls[0].restroom_id)
        if layout_room and not isinstance(restroom_map.npc_layout, TailJoinLayout):
            # V1-V4: no NPCs.
            return
        stall_manager = self._stall_manager_for(restroom_map)
        if layout_room:
            # R1d-3b: V5 runs NPCs of its own (people's bodies, real speeds
            # sped up with the game's time).
            traffic: RestroomTraffic = TailJoinTraffic(
                stall_manager,
                Random(seed),
                traffic_settings(stall_manager.restroom_id),
                layout=restroom_map.npc_layout,
                bodies=LAYOUT_BODIES,
                speed_scale=LAYOUT_SPEED_SCALE,
            )
        else:
            traffic = RestroomTraffic(
                stall_manager,
                Random(seed),
                traffic_settings(stall_manager.restroom_id),
                layout=restroom_map.npc_layout,
            )
        if populate:
            traffic.populate_initial()
        self.traffic[stall_manager.restroom_id] = traffic

    def _start_floor_traffic(self) -> None:
        """M4-1: the NPCs of every restroom of the big map, each floor one
        place (the home floor first, as _start_npc_traffic)."""
        scene = self.current_scene
        assert isinstance(scene, FloorScene)
        self.floor_ways = {}
        for floor in (HOME_FLOOR, *(floor for floor in FLOORS if floor != HOME_FLOOR)):
            plan = scene.plans[floor]
            stalls = scene.maps[floor].stall_manager
            assert stalls is not None
            self.stall_managers[plan.location_id] = stalls
            self._restroom_game_maps[plan.location_id] = scene.maps[floor]
            self._spaces[hallway_id(floor)] = plan.location_id
            ways = FloorWays(plan, partial(self.player_sees, floor))
            self.floor_ways[floor] = ways
            if floor == HOME_FLOOR and self.player is not None and self.player.class_number is not None:
                ways.home = self.player.class_number
                ways.seated = classmates(ways.classrooms[ways.home].seats, floor, self._own_random())
            turns = DoorTurns(ways.gates)
            self._grounds[hallway_id(floor)] = ways.ground
            rooms = {room.room_id: room for room in plan.npc_restrooms}
            for kind in RESTROOM_KINDS:
                room = rooms[restroom_id(kind, floor)]
                part = stalls.only(room.room_id, room.map.gender)
                traffic = FloorTraffic(
                    room,
                    part,
                    Random(self.rng.randrange(2**32)),
                    traffic_settings(room.room_id),
                    bodies=LAYOUT_BODIES,
                    speed_scale=LAYOUT_SPEED_SCALE,
                    ways=ways,
                    turns=turns,
                )
                traffic.populate_initial()
                self.traffic[room.room_id] = traffic
                self._restroom_game_maps[room.room_id] = GameMap(room.map, part)
                self._spaces[room.room_id] = plan.location_id
        # M5-1: who may walk on to which floor's.
        grounds = {floor: ways.ground for floor, ways in self.floor_ways.items()}
        for room_id, traffic in self.traffic.items():
            assert isinstance(traffic, FloorTraffic)
            traffic.other_grounds = grounds
            traffic.other_floors = {
                floor: self.traffic[restroom_id(restroom_kind(room_id), floor)]
                for floor in FLOORS
                if floor != floor_of(room_id)
            }

    def _own_random(self) -> Random:
        """Other random numbers for this game, the game's left as they are."""
        peek = Random()
        peek.setstate(self.rng.getstate())
        return Random(f"own {peek.random()}")

    def player_sees(self, floor: int, person: tuple[float, float]) -> bool:
        """M4-2: whether the player sees someone standing at ``person`` on
        ``floor`` of the big map."""
        scene = self.current_scene
        if self.player is None or not isinstance(scene, FloorScene) or scene.floor != floor:
            return False
        player = self.player
        return sees(player.rect.center, player.yaw_deg, person, scene.plan.map.walls)

    def space_of(self, location: str | None) -> str | None:
        """M4-1: the place ``location`` is part of: its floor on the big
        map, otherwise itself."""
        return self._spaces.get(location, location)  # type: ignore[arg-type]

    def traffic_at(self, location: str | None) -> list[RestroomTraffic]:
        """M4-1: the traffic of every restroom at ``location``: the one it
        is, or both on a floor of the big map."""
        return [
            traffic
            for restroom, traffic in self.traffic.items()
            if location in (restroom, self.space_of(restroom))
        ]

    def _update_restrooms(self, dt: float) -> None:
        """Keep every restroom running, including the ones not on screen."""
        if dt <= 0:
            return
        shown = (
            self.current_scene.stall_manager
            if isinstance(self.current_scene, RestroomScene)
            else None
        )
        for restroom_id, stall_manager in self.stall_managers.items():
            if stall_manager is not shown:
                # The restroom on screen updates its own doors, with the
                # player among the obstacles; here only NPCs can be in the way.
                game_map = self._restroom_game_map(restroom_id)
                update_stall_doors(game_map, dt, self.npc_door_context(restroom_id))
        bodies = self.bodies()
        for restroom_id, traffic in self.traffic.items():
            player_here = shown is not None and shown.restroom_id == self.space_of(restroom_id)
            traffic.update_player(
                self.player.rect.center
                if player_here and self.player is not None
                else None
            )
            reserved = (
                self.current_scene.is_reserved_by_player
                if player_here
                else _no_stall_reserved
            )
            traffic.update(dt, reserved, bodies)

    def npc_door_context(
        self,
        restroom_id: str,
    ) -> tuple[list[pygame.Rect], set[Stall]]:
        """NPC bodies in a restroom, and the stall doors NPCs hold open."""
        rects: list[pygame.Rect] = []
        held: set[Stall] = set()
        for traffic in self.traffic_at(restroom_id):
            rects += traffic.restroom_rects()
            held |= traffic.doors_held_open()
        return rects, held

    def take_player_notices(self, restroom_id: str) -> list[str]:
        """Things NPCs did to the player in a restroom since last asked."""
        return [
            notice
            for traffic in self.traffic_at(restroom_id)
            for notice in traffic.take_player_notices()
        ]

    def all_npcs(self) -> list[NPC]:
        return [npc for traffic in self.traffic.values() for npc in traffic.npcs]

    def npcs_at(self, location: str) -> list[NPC]:
        place = self.space_of(location)
        return [npc for npc in self.all_npcs() if self.space_of(npc.location) == place]

    def npc_rects(self, location: str) -> list[pygame.Rect]:
        """Bodies of every NPC at ``location`` (the player cannot walk
        through them)."""
        return [npc.rect for npc in self.npcs_at(location)]

    def player_bumped(self, npcs: Sequence[NPC], *, running: bool = False) -> list[str]:
        """The player just walked into ``npcs`` (07C-3): each new bump makes
        the NPC say something, adds temporary urgency (more when running)
        and leaves the player reeling for a moment. Returns what was said.

        Only a new bump counts: pushing on against someone does nothing
        more, and an NPC that just reacted lets it go for a moment.
        """
        lines = []
        for npc in npcs:
            if npc in self._bumping or self._bump_cooldowns.get(npc, 0.0) > 0:
                continue
            lines.append(npc.BUMP_LINE)
            self._bump_cooldowns[npc] = self.BUMP_COOLDOWN_S
        self._bumping = set(npcs)
        if lines:
            if self.urgency is not None:
                settings = self.urgency.settings
                self.urgency.add_temporary(
                    settings.bump_running_penalty
                    if running
                    else settings.bump_walking_penalty
                )
            if self.player is not None:
                self.player.stagger(self.BUMP_STAGGER_S)
        return lines

    def _cool_down_bumps(self, dt: float) -> None:
        for npc in list(self._bump_cooldowns):
            self._bump_cooldowns[npc] -= max(0.0, dt)
            if self._bump_cooldowns[npc] <= 0:
                del self._bump_cooldowns[npc]

    def player_location(self) -> str | None:
        if self.player is None:
            return None
        if self.current_scene is self.hallway_scene:
            return self.hallway_scene.location
        if isinstance(self.current_scene, RestroomScene):
            return self.current_scene.stall_manager.restroom_id
        return None

    def bodies(self) -> Bodies:
        player = self.player
        walkers = {
            trip.npc: trip.walker
            for traffic in self.traffic.values()
            for trip in traffic.trips
        }
        maps: dict[str, GameMap | FloorGround] = {}
        for hallway in self.hallway_scenes.values():
            maps[hallway.location] = hallway.game_map
        for restroom_id in self.traffic:
            maps[restroom_id] = self._restroom_game_map(restroom_id)
        for part in self._spaces:
            if part not in self.traffic:  # M4-1: the hallways of the big map
                maps[part] = self._grounds[part]
        return Bodies(
            walkers.keys(),
            self.player_location(),
            (lambda: player.rect) if player is not None else None,
            walkers.get,
            maps,
            player_still_s=self.player_still_s,
            spaces=self._spaces,
        )

    def _restroom_game_map(self, restroom_id: str) -> GameMap:
        """The restroom's walls, fixtures and stall doors (one per restroom,
        shared with the off-screen door updates)."""
        game_map = self._restroom_game_maps.get(restroom_id)
        if game_map is None:
            game_map = GameMap(
                self.RESTROOM_MAPS[restroom_id], self.stall_managers[restroom_id]
            )
            self._restroom_game_maps[restroom_id] = game_map
        return game_map

    def visible_npcs(self, location: str) -> list[NPC]:
        places = [location, *(part for part, whole in self._spaces.items() if whole == location)]
        return [
            npc
            for traffic in self.traffic.values()
            for place in places
            for npc in traffic.visible_npcs(place)
        ]

    @staticmethod
    def _seed_debug_stalls(stall_manager: StallManager) -> None:
        # Only the player's floor has debug scenarios.
        if stall_manager.restroom_id not in ("mens", "womens"):
            return
        if stall_manager.restroom_id == "mens":
            locked_stall = stall_manager.get_stall("mens-2")
            locked_npc = MaleNormalStudent("debug-mens-locked", "Locked occupant")
            stall_manager.enter_stall(locked_npc, locked_stall)
            locked_stall.lock_door()

            open_stall = stall_manager.get_stall("mens-3")
            smoking_npc = MaleDelinquentStudent(
                "debug-mens-smoking",
                "Smoking occupant",
                behavior=SmokingBehavior(),
                behavior_context={"smoking_allowed": True},
            )
            stall_manager.enter_stall(smoking_npc, open_stall)
            return

        out_of_order_stall = stall_manager.get_stall("womens-2")
        out_of_order_stall.set_availability(Availability.OUT_OF_ORDER)

        cleaning_stall = stall_manager.get_stall("womens-3")
        cleaning_stall.set_availability(Availability.CLEANING)


def _no_stall_reserved(stall: Stall) -> bool:
    return False


def _ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


# Gap between a restroom door and the player arriving back in the hallway,
# so the door does not send them straight back in.
HALLWAY_ARRIVAL_GAP = 24


def hallway_arrival_point(door: Door, size: tuple[int, int]) -> tuple[int, int]:
    """Where the player stands on leaving a restroom: just outside its
    hallway door, on the side facing the rest of the hallway."""
    width, height = size
    door_rect = pygame.Rect(door.rect)
    if door_rect.centerx < HALLWAY_MAP.walkable_bounds[2] // 2:
        x = door_rect.right + HALLWAY_ARRIVAL_GAP
    else:
        x = door_rect.left - HALLWAY_ARRIVAL_GAP - width
    y = door_rect.centery - height // 2
    return (x, y)


class SceneMessage:
    """A line shown at the bottom of the screen for a moment."""

    DURATION_S = 2.0

    def __init__(self) -> None:
        self.text: str | None = None
        self.remaining_s = 0.0

    def show(self, text: str) -> None:
        self.text = text
        self.remaining_s = self.DURATION_S

    def update(self, dt: float) -> None:
        if self.text is None:
            return
        self.remaining_s = max(0.0, self.remaining_s - max(0.0, dt))
        if self.remaining_s == 0:
            self.text = None


def draw_screen_message(
    surface: pygame.Surface,
    message: str,
    bottom: int,
    font: pygame.font.Font,
) -> None:
    label = font.render(message, True, (30, 30, 30))
    box = label.get_rect(midbottom=(SCREEN_SIZE[0] // 2, bottom)).inflate(24, 12)
    pygame.draw.rect(surface, (245, 245, 235), box, border_radius=6)
    pygame.draw.rect(surface, (65, 68, 74), box, 2, border_radius=6)
    surface.blit(label, label.get_rect(center=box.center))


def update_stall_doors(
    game_map: GameMap,
    dt: float,
    npc_context: tuple[list[pygame.Rect], set[Stall]],
    extra_rects: Sequence[pygame.Rect] = (),
) -> None:
    """Advance every stall door of a restroom.

    Everyone present (the player, if given, and NPCs) is an obstacle a
    closing door stops short of. An NPC in a doorway, or walking out through
    its door, keeps that door open: NPCs do not push doors aside, so it must
    not swing shut in front of them. The player does not hold doors (05D):
    a door closes until it touches them, and they push it open again by
    walking into it.
    """
    if game_map.stall_manager is None:
        return
    npc_rects, held = npc_context
    rects = (*extra_rects, *npc_rects)
    for stall in game_map.stall_manager.stalls.values():
        hold_open = stall in held or game_map.should_hold_stall_door_open(
            stall,
            npc_rects,
        )
        stall.update_door(dt, hold_open=hold_open, obstacles=rects)


class StartScene:
    def __init__(self, manager: SceneManager) -> None:
        self.manager = manager
        self.title_font = pygame.font.Font(None, 64)
        self.button_font = pygame.font.Font(None, 38)
        self.hint_font = pygame.font.Font(None, 26)
        self.selected_gender = "male"
        self.buttons = {
            "male": pygame.Rect(390, 350, 220, 86),
            "female": pygame.Rect(670, 350, 220, 86),
        }

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if event.type == pygame.KEYDOWN:
            if event.key in (pygame.K_a, pygame.K_LEFT):
                self.selected_gender = "male"
            elif event.key in (pygame.K_d, pygame.K_RIGHT):
                self.selected_gender = "female"
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.manager.start_new_character(self.selected_gender)
            return
        if event.type != pygame.MOUSEBUTTONDOWN or event.button != 1:
            return
        position = logical_mouse_position if logical_mouse_position is not None else event.pos
        for gender, button in self.buttons.items():
            if button.collidepoint(position):
                self.manager.start_new_character(gender)
                return

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        pass

    def render(self, surface: pygame.Surface) -> None:
        surface.fill((226, 235, 239))
        title = self.title_font.render("Toilet Waiting Simulator", True, (38, 51, 62))
        surface.blit(title, title.get_rect(center=(SCREEN_SIZE[0] // 2, 235)))
        for gender, button in self.buttons.items():
            color = (75, 126, 181) if gender == "male" else (181, 91, 132)
            pygame.draw.rect(surface, color, button, border_radius=10)
            selected = gender == self.selected_gender
            border_color = (245, 205, 110) if selected else (40, 48, 57)
            border_width = 5 if selected else 3
            pygame.draw.rect(
                surface,
                border_color,
                button,
                border_width,
                border_radius=10,
            )
            label = "Male Character" if gender == "male" else "Female Character"
            text = self.button_font.render(label, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=button.center))
        hint = self.hint_font.render(
            "A/D or Arrow Keys: Select | Enter: Confirm",
            True,
            (48, 58, 68),
        )
        surface.blit(hint, hint.get_rect(center=(SCREEN_SIZE[0] // 2, 490)))


class HallwayScene:
    def __init__(
        self,
        manager: SceneManager,
        player: Player,
        renderer: MapRenderer,
        floor: int = HOME_FLOOR,
    ) -> None:
        self.manager = manager
        self.player = player
        self.renderer = renderer
        self.floor = floor
        self.location = hallway_id(floor)
        self.game_map = GameMap(HALLWAY_MAPS[floor])
        self.camera = Camera(self.game_map.data.walkable_bounds[2], SCREEN_SIZE[0])
        self.camera.center_on(self.player.rect.centerx)
        # 07C-3: what an NPC said to the player, shown for a moment.
        self.message = SceneMessage()

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        return

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        self.message.update(dt)
        if not self.manager.in_transition:
            running = bool(pressed_keys[pygame.K_LSHIFT] or pressed_keys[pygame.K_RSHIFT])
            npcs = self.manager.npcs_at(self.location)
            self.player.update(
                dt,
                pressed_keys,
                self.game_map,
                running=running,
                obstacles=[npc.rect for npc in npcs],
            )
            bumped = [npcs[i] for i in self.player.bumped]
            for line in self.manager.player_bumped(bumped, running=running):
                self.message.show(line)
        self.camera.follow(self.player.rect.centerx, dt)
        if self.manager.in_transition:
            return
        door = self.touched_door()
        if door is not None:
            self.manager.walk_into_restroom(door)
            return
        entrance = self.touched_stairs()
        if entrance is not None:
            self.manager.walk_onto_stairs(entrance)

    def touched_door(self) -> Door | None:
        for door in self.game_map.data.doors:
            if self.player.rect.colliderect(door.rect):
                return door
        return None

    def touched_stairs(self) -> StairEntrance | None:
        for entrance in self.game_map.data.stairs:
            if self.player.rect.colliderect(entrance.rect):
                return entrance
        return None

    def view_offset(self) -> tuple[int, int]:
        """Where the hallway's (0, 0) is drawn on the screen."""
        return (-round(self.camera.x), 0)

    def render(self, surface: pygame.Surface) -> None:
        self.renderer.draw_hallway(surface, self.game_map, self.camera.x)
        offset = self.view_offset()[0]
        for person in self.draw_order():
            if person is self.player:
                self._draw_player(surface, offset)
            else:
                self.renderer.draw_npc(surface, person.rect.move(offset, 0), person.gender)
        if self.message.text is not None:
            draw_screen_message(
                surface, self.message.text, SCREEN_SIZE[1] - 50, self.renderer.message_font
            )

    def draw_order(self) -> list:
        """Everyone in the hallway, farthest first: whoever stands lower on
        the floor is nearer the viewer and is drawn over the others."""
        people = [*self.manager.visible_npcs(self.location), self.player]
        return sorted(people, key=lambda person: person.rect.bottom)

    def _draw_player(self, surface: pygame.Surface, offset: int) -> None:
        rect = self.player.rect.move(offset, 0)
        pygame.draw.rect(surface, self.player.color, rect)
        if self.player.class_number is not None:
            text = self.renderer.small_font.render(
                f"Class {self.player.class_number}", True, (25, 30, 35)
            )
            surface.blit(text, text.get_rect(midbottom=(rect.centerx, rect.top - 4)))


class RestroomScene:
    MESSAGE_DURATION = 2.0

    def __init__(
        self,
        manager: SceneManager,
        player: Player,
        renderer: MapRenderer,
        restroom_map: MapData,
        stall_manager: StallManager | None = None,
    ) -> None:
        self.manager = manager
        self.player = player
        self.renderer = renderer
        self.stall_manager = (
            stall_manager
            if stall_manager is not None
            else StallManager.from_map_data(restroom_map)
        )
        self.game_map = GameMap(restroom_map, self.stall_manager)
        self.surface = pygame.Surface(RESTROOM_VIEW_SIZE)
        self.interaction_message: str | None = None
        self.message_remaining = 0.0

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        if event.type != pygame.KEYDOWN:
            return

        if event.key == pygame.K_e:
            own_stall = self.current_stall()
            if own_stall is not None:
                # Inside a stall E means the toilet, never knocking.
                self._try_use_toilet(own_stall)
                return
            stall = self.nearby_stall()
            if stall is None:
                return
            result = stall.knock()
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
            # Only from inside: the door swings inwards, so it is pulled open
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
        if self.manager.state is not GameState.PLAYING:
            return
        if not self.manager.in_transition:
            npcs = self.manager.npcs_at(self.stall_manager.restroom_id)
            self.player.update(
                dt,
                pressed_keys,
                self.game_map,
                # R1c: the player can run in a restroom too.
                running=_held(pressed_keys, pygame.K_LSHIFT)
                or _held(pressed_keys, pygame.K_RSHIFT),
                obstacles=[npc.rect for npc in npcs],
                facing_deg=self.player.yaw_deg if self.manager.first_person else None,
            )
            for line in self.manager.player_bumped([npcs[i] for i in self.player.bumped]):
                self._show_message(line)
            if self._touches_exit():
                self.manager.walk_out_of_restroom()
            self._report_door_contacts()
        for message in self.manager.take_player_notices(self.stall_manager.restroom_id):
            self._show_message(message)
        elapsed = max(0.0, dt)
        update_stall_doors(
            self.game_map,
            elapsed,
            self.manager.npc_door_context(self.stall_manager.restroom_id),
            (self.player.rect,),
        )
        if self.interaction_message is not None:
            self.message_remaining = max(0.0, self.message_remaining - elapsed)
            if self.message_remaining == 0:
                self.interaction_message = None

    def render(self, surface: pygame.Surface) -> None:
        self.renderer.draw(self.surface, self.game_map)
        traffics = self.traffics()
        for traffic in traffics:
            # R1d-3c-2d: where the player may line up, on the floor.
            for spot in traffic.player_spots():
                self.renderer.draw_player_spot(self.surface, spot, PLAYER_SPOT_RADIUS)
        npcs = self.manager.visible_npcs(self.stall_manager.restroom_id)
        own_stall = self.current_stall()
        if (
            own_stall is not None
            and own_stall.occupant is not None
            and self.is_here(own_stall.occupant)
            and own_stall.occupant not in npcs
        ):
            # Whoever shares the player's stall is always in plain sight.
            npcs.append(own_stall.occupant)
        for npc in npcs:
            self.renderer.draw_npc(self.surface, npc.rect, npc.gender)
        if not traffics and self.manager.is_layout_room(self.stall_manager.restroom_id):
            # Prototypes without NPCs: where their lines would stand.
            self._draw_layout_spots()
        self.player.draw(self.surface)
        surface.fill((0, 0, 0))
        surface.blit(self.surface, self.view_offset())

        hint = self.key_hint()
        if hint is not None:
            self._draw_screen_message(surface, hint, SCREEN_SIZE[1] - 14)

        if self.interaction_message is not None:
            self._draw_screen_message(
                surface,
                self.interaction_message,
                SCREEN_SIZE[1] - 50,
                font=self.renderer.message_font,
            )

        place = self.queue_place()
        if place is not None:
            self._draw_screen_message(
                surface,
                f"In line: {_ordinal(place)}",
                SCREEN_SIZE[1] - 86,
            )

    def key_hint(self) -> str | None:
        """The keys the player may press here, as shown at the bottom of
        the screen (T1-2a: read by the 3D view too)."""
        stall = self.nearby_stall()
        own_stall = self.current_stall()
        if own_stall is not None:
            parts = []
            if own_stall.is_near_toilet(self.player.rect.center):
                parts.append("E: Use Toilet")
            parts.append(
                "L: Unlock" if own_stall.lock_state is LockState.LOCKED else "L: Lock"
            )
            if stall is own_stall:
                parts.append("F: Open Door")
            return "  |  ".join(parts)
        if stall is not None:
            return "E: Knock"
        return None

    def _draw_layout_spots(self) -> None:
        """R1d-1: where the lines of a layout prototype would stand."""
        assert self.manager.layout is not None
        for line in self.manager.layout.queue_spots:
            for spot in line:
                pygame.draw.circle(self.surface, (90, 120, 150), spot, PLAYER_SIZE // 2, 1)

    def fp_camera(self) -> FirstPersonCamera:
        """The first-person view from the player's eyes (R1b)."""
        return FirstPersonCamera(
            self.player.rect.center,
            self.player.yaw_deg,
            pitch_deg=self.player.pitch_deg,
        )

    @staticmethod
    def view_offset() -> tuple[int, int]:
        """Where the restroom's (0, 0) is drawn on the screen (centred)."""
        return (
            (SCREEN_SIZE[0] - RESTROOM_VIEW_SIZE[0]) // 2,
            (SCREEN_SIZE[1] - RESTROOM_VIEW_SIZE[1]) // 2,
        )

    def _report_door_contacts(self) -> None:
        """Say what happened when the player walked into a stall door."""
        for _, result in self.player.door_contacts:
            code = result.result_code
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
        return self.manager.traffic_at(self.stall_manager.restroom_id)

    def is_here(self, npc: NPC) -> bool:
        """Whether ``npc`` is in this scene."""
        return self.manager.space_of(npc.location) == self.stall_manager.restroom_id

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
    }

    def _try_use_toilet(self, stall: Stall) -> None:
        result = stall.check_player_use(self.player.rect.center)
        if result.success:
            self.manager.complete_attempt()
            return
        message = self.USE_FAILURE_MESSAGES.get(result.result_code)
        if message is not None:
            self._show_message(message)

    def _touches_exit(self) -> bool:
        return any(
            self.player.rect.colliderect(door.rect)
            for door in self.game_map.data.doors
        )

    def _show_message(self, message: str) -> None:
        self.interaction_message = message
        self.message_remaining = self.MESSAGE_DURATION

    def _draw_screen_message(
        self,
        surface: pygame.Surface,
        message: str,
        bottom: int,
        *,
        font: pygame.font.Font | None = None,
    ) -> None:
        draw_screen_message(
            surface, message, bottom, self.renderer.font if font is None else font
        )


class FloorScene(RestroomScene):
    """M1b: a whole floor of the big map (floor_plan) in one scene: the
    classrooms, the hallway, both restrooms and the stairwells, walked in
    first person with no scene change. Stalls work as in a restroom (both
    restrooms' at once: one stall manager for the floor). ``render`` is the
    map from above, following the player (frontend3d draws what they see).
    M4-1: every floor's restrooms have NPCs (floor_traffic).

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
        renderer: MapRenderer,
        plan: FloorPlan,
    ) -> None:
        stalls = StallManager(plan.location_id, plan.map.stalls, any_restroom=True)
        super().__init__(manager, player, renderer, plan.map, stalls)
        self.plans = {
            floor: plan if floor == plan.floor else floor_plan(floor) for floor in MAP_FLOORS
        }
        self.maps = {plan.floor: self.game_map}
        for floor, other in self.plans.items():
            if floor != plan.floor:
                manager_ = StallManager(other.location_id, other.map.stalls, any_restroom=True)
                self.maps[floor] = GameMap(other.map, manager_)
        self.plan = plan
        self.elevation = 0.0
        self.eye_elevation = 0.0
        self._auto_pitch = False
        self._pitch_hold_s = 0.0
        _, _, width, height = plan.map.walkable_bounds
        # (M1c-1: the ground floor's reaches farther, out to its planters.)
        sky = max((rect[1] + rect[3] for other in self.plans.values() for rect in other.map.sky), default=height)
        # The whole floor, drawn only where it is seen (_view).
        self.surface = pygame.Surface((width, max(height, sky)))

    @property
    def floor(self) -> int:
        return self.plan.floor

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        super().update(dt, pressed_keys)
        if self.manager.state is not GameState.PLAYING:
            return
        uphill = self._follow_steps()
        follow = min(1.0, max(0.0, dt) / EYE_FOLLOW_S)
        self.eye_elevation += (self.elevation - self.eye_elevation) * follow
        self._tilt_on_stairs(dt, uphill)

    def fp_camera(self) -> FirstPersonCamera:
        camera = super().fp_camera()
        camera.eye_height = FP_EYE_HEIGHT + self.eye_elevation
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

    def _view(self, size: tuple[int, int]) -> pygame.Rect:
        rect = pygame.Rect((0, 0), size)
        rect.center = self.player.rect.center
        return rect

    def view_offset(self) -> tuple[int, int]:  # type: ignore[override]
        """Where the floor's (0, 0) is drawn on the screen: the player in
        the middle."""
        view = self._view(SCREEN_SIZE)
        return (-view.x, -view.y)

    def render(self, surface: pygame.Surface) -> None:
        self.surface.set_clip(self._view(SCREEN_SIZE))
        super().render(surface)
