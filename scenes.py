from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from enum import Enum, auto
from random import Random

import pygame

from bumps import BUMP_STAGGER_S, Bumps
from caught import CAUGHT_LINE, Watch, other_kind
from collision import Bodies
from floor_scene import FloorScene, PlayScene
from fp_camera import FP_PITCH_LIMIT_DEG
from game_session import Attempt, CharacterSession, FailureReason
from layout_prototypes import PX_PER_M
from layout_prototypes import RUN_SPEED as LAYOUT_RUN_SPEED
from layout_prototypes import BODIES as LAYOUT_BODIES
from layout_prototypes import WALK_SPEED as LAYOUT_WALK_SPEED
from floor_plan import FloorPlan, floor_plan
from hud import PauseMenu, PauseMenuAction, ResultsPanel
from leaderboard import Leaderboard, new_record
import campus_plan
from map_data import (
    FLOORS,
    HOME_FLOOR,
    RESTROOM_KINDS,
    classroom_spawn,
    restroom_id,
    restroom_kind,
)
from npc import NPC
from npc_walker import STILL_SPEED
from school import School
from stall_events import StallEvents
from player import Player, held
from player_sight import sees
from traffic_settings import BREAK_LENGTH_S
from defecation import Defecation
from felt_urgency import FeltUrgency, Reading
from rewards import Moment, Rewards
from achievements import MEET_M, pupil_of
from urgency import Activity, UrgencySettings, UrgencySystem

def urgency_settings(break_length_s: float = BREAK_LENGTH_S) -> UrgencySettings:
    """The player's urgency. P3-24: walking and running as fast as the
    player does on the big map; G4-4 (the user): from nothing, at the rate
    that has it full, standing still, at the end of break FULL_AT_BREAK
    (the classes before then adding theirs)."""
    settings = UrgencySettings(walking_speed=LAYOUT_WALK_SPEED, running_speed=LAYOUT_RUN_SPEED)
    rest = 100.0 - settings.initial_base_urgency - settings.class_lasting * (FULL_AT_BREAK - 1)
    return replace(settings, base_rate=rest / (FULL_AT_BREAK * break_length_s))


class GameState(Enum):
    COVER = auto()  # G1: the title; a click or a key goes on
    START = auto()  # choosing who to be (and the way out, the leaderboard)
    LOADING = auto()  # G2: the photos while the 3D world is built
    FLY_IN = auto()  # G2: the camera flies in to the player's desk
    PLAYING = auto()
    PAUSED = auto()
    IN_CLASS = auto()  # M5-3b: between two breaks (the screen goes dark)
    FAILING = auto()  # G1: the failure's few seconds, then GAME_OVER
    GAME_OVER = auto()  # G1: the results, a failure
    SUCCESS = auto()  # G1: the results, a success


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
# M5-3b (the user): the break over, class is passed over (the screen dark
# this long) to the next break: nobody still on their way back is waited
# for. G5-3 (the user): as long as the class's music (was 5 s), skipped
# by a key or a click.
CLASS_TIME_S = 12.0
# G1 (the user): the last break of the day; not done by its end is a
# failure (urgency would be full by then anyway).
LAST_BREAK = 7
# G4-4 (the user): standing still all the while, the urgency is full at the
# end of this break (a little before the day is out: the rewards matter).
FULL_AT_BREAK = 6
# G1: how long the failure is seen, and the results before choosing again
# (a click or a key: at once).
FAILING_S = 2.5
RESULTS_S = 5.0
RESULTS_CALM_S = 1.0  # G4-11: a click closes the results only after this
# B5 (the user): caught in the other gender's restroom, the cry is heard
# this long, then the player shakes their head this long (frontend3d).
# G5-3 (the user): the cry is heard from when they are spotted (caught.py),
# so the head is shaken at once, as the sound ends (assets/sounds/game/spotted).
CAUGHT_SAY_S = 0.0
CAUGHT_SHAKE_S = 1.7
SPOTTED_LINE = "被看到了！快躲起來！"
# G5-3 (the user): a success cheered this long (the sound), then the results
CHEER_S = 4.0
# G5-3: a class is skipped (a key, a click) only after this (keys mashed at
# the bell's do not skip it)
CLASS_CALM_S = 1.0
CAUGHT_S = CAUGHT_SAY_S + CAUGHT_SHAKE_S
# G4-5b (the user): hidden in a stall of the other gender's restroom this
# long before the bell, everyone else leaves it (RestroomTraffic.clear_out).
CLEAR_OUT_S = 20.0
DONE_THERE_LINE = "拉完了！趁上課前溜出去，別被看到。"
# G2: the loading screen's photos (frontend3d.intro3d), each this long; it
# goes on once they are all seen, or skipped (only once the world is
# built: ``world_ready``, which the front end sets); then the fly-in.
INTRO_SLIDES = 6
SLIDE_S = 2.4
INTRO_S = INTRO_SLIDES * SLIDE_S
FLY_IN_S = 3.0




class SceneManager:
    def __init__(
        self,
        *,
        npc_traffic: bool = False,
        rng_seed: int | None = None,
        floor_plan: FloorPlan | None = None,
        leaderboard: Leaderboard | None = None,
    ) -> None:
        # M1b: the floor of the big map the player starts on (RF-2b: the
        # only world there is; HOME_FLOOR unless given), at their desk.
        self.floor_plan = floor_plan if floor_plan is not None else _home_plan()
        # M4: NPCs on every floor.
        self.npc_traffic = npc_traffic
        self.rng = Random(rng_seed)
        # RF-4a: the restrooms of the big map, their NPCs, who is where.
        self.school = School(self.player_sees, self.player_eye)
        self.pause_menu = PauseMenu()
        self.results_panel = ResultsPanel()
        # G1: every game's end (in memory only unless given a file's).
        self.leaderboard = leaderboard if leaderboard is not None else Leaderboard()
        self.last_place: int | None = None  # the last game's on the leaderboard
        self.state = GameState.COVER
        self.character_session: CharacterSession | None = None
        self.attempt: Attempt | None = None
        self.failure_reason: FailureReason | None = None
        # G1: how long the failure (FAILING) or the results are still shown.
        self.ending_left_s = 0.0
        self.quit_requested = False  # G1: the way out chosen (the window closes)
        # G2: a game starts with the loading screen and the fly-in (main.py
        # with no options; tests and --map: at once); the front end says
        # when its world is built.
        self.intro = False
        self.world_ready = False
        self.intro_s = 0.0
        self.intro_skipped = False
        self.mouse_position = (-1, -1)
        self.urgency: UrgencySystem | None = None
        # G4-6: the urgency as felt (what the colon shows; over 100 too long
        # is a failure as well)
        self.felt: FeltUrgency | None = None
        # M2a: set when the player tilts the view (FloorScene reads it).
        self.pitch_touched = False
        self.player: Player | None = None
        self.floor = HOME_FLOOR
        # M5-3b: which break of the attempt it is, how long since its bell,
        # and (IN_CLASS) how long until the next.
        self.break_number = 1
        self.break_s = 0.0
        self.class_left_s = 0.0
        self.break_length_s = BREAK_LENGTH_S
        # M5-3c: some of every class go out of the building (False: nobody).
        self.going_out = True
        # B3-1: stalls go out of use (stall_events; main.py's game: True;
        # tests and replay: none, as before).
        self.stall_troubles = False
        # 07C-3: NPCs the player is walking into, and who spoke lately.
        self.bumps = Bumps()
        # B5: who sees the player in the other gender's restroom; how long
        # this failure is seen (CAUGHT_S when caught).
        self.watch = Watch()
        self.failing_s = FAILING_S
        # G4-4: what eases the urgency (rewards.py), each game; whether the
        # player is in the other gender's restroom, out of the stalls and
        # seen by nobody (from _caught, each frame)
        self.rewards = Rewards()
        # G4-8: walked into someone or a wall, stall doors knocked on, since
        # the rewards last looked
        self.bumped_since = False
        self.knocked_since: list = []
        # G5-3: for the sounds (frontend3d.sound3d): doors pushed open on
        # someone, those who cut in ahead of the player, pushes, and the
        # clogged toilets found (each once a break)
        self.running = False
        self.barged_count = 0
        self.cut_in_count = 0
        self.push_count = 0
        self.poop_found: set = set()
        self.bumped_people_since: list = []
        self.tried_since: list = []
        self.barged_since: list = []
        self.sneaking = False
        # G4-5a: sitting on a toilet, getting it out (None: not)
        self.defecation: Defecation | None = None
        # G4-5b: done in the other gender's restroom, it is a success only
        # once out of it (its id; None: not so)
        self.sneak_out_of: str | None = None
        # 07T-2a, debug only: the player's urgency stands still.
        self.urgency_frozen = False
        # 07B-3a.2: how long the player has stood where they are (NPCs wait
        # for, rather than go round, someone who just stopped).
        self.player_still_s = 0.0
        # The player is seen in first person (frontend3d draws it): moved
        # the way they face (Player.yaw_deg); False, by the map's directions.
        self.first_person = False
        self.current_scene: StartScene | FloorScene = StartScene(self)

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

        clicked = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        if self.state is GameState.IN_CLASS:  # G5-3 (the user): a key or a click skips it
            if (clicked or event.type == pygame.KEYDOWN) and self.class_left_s <= CLASS_TIME_S - CLASS_CALM_S:
                self.class_left_s = 0.0
            return
        if self.state is GameState.FAILING:  # nothing to do then
            return

        if self.state is GameState.FLY_IN:  # B6 (the user): skipped too, at once at the desk
            if clicked or event.type == pygame.KEYDOWN:
                self.ending_left_s = 0.0
                self.state = GameState.PLAYING
            return

        if self.state is GameState.LOADING:  # G2: skipped, once the world is built
            if (clicked or event.type == pygame.KEYDOWN) and self.world_ready:
                self.intro_skipped = True
            return

        if self.state is GameState.COVER:  # G1
            if clicked or event.type == pygame.KEYDOWN:
                self.state = GameState.START
            return

        if self.cheering:  # G5-3: F or a click goes on to the results at once
            if (event.type == pygame.KEYDOWN and event.key == pygame.K_f) or clicked:
                self.ending_left_s = RESULTS_S
            return
        if self.state in (GameState.GAME_OVER, GameState.SUCCESS):  # G1: the results
            # G4-11 (the user): F or a click closes them (E, mashed to push,
            # did at once; a click mashed so, not in the first RESULTS_CALM_S)
            calm = self.ending_left_s <= RESULTS_S - RESULTS_CALM_S
            if (event.type == pygame.KEYDOWN and event.key == pygame.K_f) or (clicked and calm):
                self.change_character()
            return

        if event.type == pygame.KEYDOWN and event.key == pygame.K_r and self.state is GameState.PLAYING:
            return
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            if self.state is GameState.PLAYING:
                self.state = GameState.PAUSED
                return
            if self.state is GameState.PAUSED:
                self.state = GameState.PLAYING
                return

        if self.state is GameState.PAUSED:
            if clicked:
                action = self.pause_menu.action_at(
                    self._event_logical_position(event, logical_mouse_position)
                )
                if action is PauseMenuAction.RESUME:
                    self.state = GameState.PLAYING
                elif action is PauseMenuAction.SKIP_BREAK:
                    self.skip_break()
                elif action is PauseMenuAction.GIVE_UP:
                    self.finish_attempt(FailureReason.GIVE_UP)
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

        if self.state is GameState.START:
            self.current_scene.update(dt, pressed_keys)
            return

        if self.state is GameState.LOADING:  # G2
            self.intro_s += max(0.0, dt)
            if self.world_ready and (self.intro_skipped or self.intro_s >= INTRO_S):
                self.state = GameState.FLY_IN
                self.ending_left_s = FLY_IN_S
            return

        if self.state is GameState.FLY_IN:
            self.ending_left_s = max(0.0, self.ending_left_s - max(0.0, dt))
            if self.ending_left_s <= 1e-9:
                self.state = GameState.PLAYING
            return

        if self.state in (GameState.FAILING, GameState.GAME_OVER, GameState.SUCCESS):
            self.ending_left_s = max(0.0, self.ending_left_s - max(0.0, dt))
            if self.ending_left_s <= 1e-9:
                if self.state is GameState.FAILING:
                    self.state = GameState.GAME_OVER
                    self.ending_left_s = RESULTS_S
                else:
                    self.change_character()
            return

        if self.state is GameState.IN_CLASS:
            self.class_left_s = max(0.0, self.class_left_s - max(0.0, dt))
            if self.class_left_s <= 1e-9:
                self._next_break()
            return

        if (
            self.state is not GameState.PLAYING
            or self.player is None
            or self.urgency is None
        ):
            return

        if self.attempt is not None and dt > 0:
            self.attempt.elapsed_s += dt
        if dt > 0:
            self.break_s += dt
        self.bumps.cool_down(dt)
        # P3-22: how far its middle went (turning, the body's corner moves).
        previous_middle = self._player_middle()
        self.current_scene.update(dt, pressed_keys)
        distance = self._player_middle().distance_to(previous_middle)
        actual_speed = distance / dt if dt > 0 else 0.0
        if actual_speed < STILL_SPEED:
            self.player_still_s += max(0.0, dt)
        else:
            self.player_still_s = 0.0
        activity = self._activity_for_speed(actual_speed)
        # G5-3: for the panting (frontend3d.sound3d): Shift held and moving
        # (G5-3.1, the user: only running; a walk a little over the walking
        # speed counts as running for the urgency, not for this)
        shift = held(pressed_keys, pygame.K_LSHIFT) or held(pressed_keys, pygame.K_RSHIFT)
        self.running = shift and activity is not Activity.IDLE and actual_speed >= STILL_SPEED
        self._clear_out()
        self._update_restrooms(dt)
        if self._caught(dt):
            return
        if self._sneaked_out():
            return
        self._end_of_break()
        if self.urgency_frozen or self.defecation is not None:  # (G4-5a: sitting, it grows no more)
            return
        self.urgency.update_values(dt, activity, actual_speed)
        eased = self.rewards.tick(dt, self._moment(activity, distance), self.urgency)
        if eased > 0 and self.felt is not None:  # G4-7: the felt one too, at once
            self.felt.relieve(eased)
        if self.felt is not None:  # G4-6: felt, from the true one and what the player does
            self.felt.tick(dt, Reading(self.urgency.total_urgency, activity))
        if self.urgency.check_failure() or (self.felt is not None and self.felt.failed):
            self.finish_attempt(FailureReason.URGENCY)

    def _moment(self, activity: Activity, moved_px: float) -> Moment:
        """What the rewards go by this frame (G4-8: the achievements too);
        the bumps and knocks since the last are taken."""
        player, felt = self.player, self.felt
        room = self._restroom_here()
        bumped, self.bumped_since = self.bumped_since, False
        knocked, self.knocked_since = tuple(self.knocked_since), []
        people, self.bumped_people_since = tuple(self.bumped_people_since), []
        tried, self.tried_since = tuple(self.tried_since), []
        barged, self.barged_since = tuple(self.barged_since), []
        return Moment(
            self.sneaking, self._line_stall(),
            floor=self.floor, spot=self._campus_spot(),
            restroom=None if room is None else room.room_id,
            own_kind=next(kind for kind in RESTROOM_KINDS if kind != other_kind(player.gender)),
            break_number=self.break_number, second=self.break_s,
            bumped=bumped, moving=activity is not Activity.IDLE, moved_px=moved_px,
            cramping=felt is not None and felt.cramping, knocked=knocked,
            bumped_people=people, tried=tried, barged=barged,
            cut_ahead=self._cut_ahead(),
            over_s=0.0 if felt is None else felt.over_s, felt=0.0 if felt is None else felt.value,
            near=self._pupils_near() if self.rewards.achievements.wants_near else (),
        )

    def _cut_ahead(self) -> tuple[str, ...]:
        cut = tuple(pupil_of(npc) for npc in self.school.take_cut_ahead())
        self.cut_in_count += len(cut)  # G5-3
        return cut

    def found_poop(self, stall) -> None:
        """G5-3: the player saw ``stall``'s clogged toilet (pushed its door
        open, or tried it)."""
        self.poop_found.add((self.break_number, self.floor, stall.restroom_id, stall.stall_id))

    def _pupils_near(self) -> tuple[str, ...]:
        """G4-8: who is within MEET_M of the player (the pupils they are)."""
        scene, player = self.current_scene, self.player
        if not isinstance(scene, FloorScene) or player is None:
            return ()
        at = pygame.Vector2(player.rect.center)
        reach = MEET_M * PX_PER_M
        return tuple(pupil_of(npc) for npc in self.school.npcs_at(scene.stall_manager.restroom_id)
                     if at.distance_to(npc.position) <= reach)

    def _campus_spot(self) -> tuple[float, float] | None:
        """G4-8: out of the home building on the campus (the ground floor,
        past its walkway): where, campus m."""
        if self.floor != min(FLOORS) or self.player is None:
            return None
        spot = campus_plan.from_map(*self.player.rect.center)
        for x0, y0, x1, y1 in (campus_plan.home_rect(), campus_plan.home_front()):
            if x0 <= spot[0] <= x1 and y0 <= spot[1] <= y1:
                return None
        return spot

    def tried_toilet(self, stall, clogged: bool) -> None:
        """G4-8: the player tried ``stall``'s toilet (sat down, or it was
        clogged)."""
        self.tried_since.append(((self.floor, stall.restroom_id, stall.stall_id), clogged))
        if clogged:
            self.found_poop(stall)

    def barged_in(self, npc) -> None:
        """G4-8: the player pushed open the unlocked door of ``npc``'s stall."""
        self.barged_since.append(pupil_of(npc))
        self.barged_count += 1

    def knocked_on(self, stall) -> None:
        """G4-8: the player knocked on ``stall``'s door (FloorScene)."""
        self.knocked_since.append((self.floor, stall.restroom_id, stall.stall_id))

    def sit_down(self, stall) -> None:
        """G4-5a: on the toilet of ``stall``, to get it out."""
        if self.urgency is not None:
            self.defecation = Defecation(stall, self.urgency, self.felt)

    def push(self) -> bool:
        """G4-5a: a push (E, the left button): whether it counted; all
        out, it is a success."""
        sitting = self.defecation
        if sitting is None or self.urgency is None or self.state is not GameState.PLAYING:
            return False
        counted = sitting.push(self.break_s, self.urgency)
        if counted:
            self.push_count += 1  # G5-3
        if sitting.done:
            self.defecation = None
            if self._other_kinds(sitting.stall.restroom_id):
                # G4-5b (the user): out of there unseen before the bell first
                self.sneak_out_of = sitting.stall.restroom_id
                if isinstance(self.current_scene, FloorScene):
                    self.current_scene._show_message(DONE_THERE_LINE)
            else:
                self.complete_attempt()
        return counted

    def stand_up(self) -> None:
        """G4-5a: off the toilet; what is out stays out."""
        self.defecation = None

    def _line_stall(self):
        """G4-4: the stall whose line the player is in (None: none)."""
        scene = self.current_scene
        if not isinstance(scene, PlayScene):
            return None
        for traffic in scene.traffics():
            place = traffic.player_place()
            if place is not None:
                return place[0]
        return None

    def _other_kinds(self, room_id: str) -> bool:
        """Whether ``room_id`` is a restroom of the other gender's."""
        player = self.player
        return player is not None and restroom_kind(room_id) == other_kind(player.gender)

    def _restroom_here(self):
        """The restroom (FloorRestroom) the player is in on this floor, if
        any."""
        scene, player = self.current_scene, self.player
        if not isinstance(scene, FloorScene) or player is None:
            return None
        at = player.rect.center
        return next((room for room in scene.plan.npc_restrooms if _within(room.map.walkable_bounds, at)), None)

    def _clear_out(self) -> None:
        """G4-5b (the user): hidden in a stall of the other gender's restroom
        in the last CLEAR_OUT_S of the break, everyone but those in its
        stalls leaves it, and nobody else comes in."""
        scene = self.current_scene
        if not isinstance(scene, FloorScene) or self.break_left_s > CLEAR_OUT_S:
            return
        stall = scene.current_stall()
        if stall is None or not self._other_kinds(stall.restroom_id):
            return
        traffic = self.school.traffic.get(stall.restroom_id)
        if traffic is not None:
            traffic.clear_out()

    def _sneaked_out(self) -> bool:
        """G4-5b: done in the other gender's restroom and out of it now (not
        seen: _caught first): a success."""
        room_id = self.sneak_out_of
        if room_id is None:
            return False
        room = self._restroom_here()
        if room is not None and room.room_id == room_id:
            return False
        self.sneak_out_of = None
        return self.complete_attempt()

    def _caught(self, dt: float) -> bool:
        """B5: seen in the other gender's restroom (caught.Watch): the one
        who saw cries out, and it is over."""
        scene, player = self.current_scene, self.player
        assert player is not None
        trips = [trip for traffic in self.school.traffic.values() for trip in traffic.trips]
        self.sneaking = False
        if not isinstance(scene, FloorScene):
            self.watch.follow(trips)
            return False
        at = player.rect.center
        room = self._restroom_here()
        stall = scene.current_stall()
        walls = [] if room is None else [pygame.Rect(wall) for wall in (*room.map.walls, *room.map.partitions)]
        seen_by = self.watch.update(
            dt,
            player.gender,
            None if room is None else room.room_id,
            at,
            stall is not None and stall.door.is_fully_closed,
            trips,
            walls,
            lambda point: scene.stall_manager.stall_containing(point) is not None,
        )
        if seen_by is None and self.watch.spotted:  # G5-3: to get away
            scene._show_message(SPOTTED_LINE)
        if seen_by is None:
            # G4-4: in there, out of the stalls, seen by nobody
            self.sneaking = (
                room is not None and restroom_kind(room.room_id) == other_kind(player.gender)
                and scene.stall_manager.stall_containing(at) is None and self.watch.seen_s == 0
            )
            return False
        scene._show_message(CAUGHT_LINE)
        return self.finish_attempt(FailureReason.CAUGHT)

    def _player_middle(self) -> pygame.Vector2:
        player = self.player
        assert player is not None
        return player.position + pygame.Vector2(player.width, player.height) / 2

    @property
    def break_left_s(self) -> float:
        """M5-3b: how long until the bell for class."""
        return max(0.0, self.break_length_s - self.break_s)

    def _end_of_break(self) -> None:
        """M5-3b: at the bell for class, class (the screen dark) and then
        the next break."""
        if self.state is GameState.PLAYING and self.break_s >= self.break_length_s:
            self._to_class()

    def _to_class(self) -> None:
        """M5-3b: class, and then the next break; G1: after the last
        break, none (urgency would be full: a failure). G4-5b (the user):
        done in the other gender's restroom and still in there, a failure;
        not done in there, the class adds more."""
        if self.sneak_out_of is not None:
            self.finish_attempt(FailureReason.LATE)
            return
        if self.break_number >= LAST_BREAK:
            self.finish_attempt(FailureReason.URGENCY)
            return
        # G4-4 (the user): a class adds to the lasting urgency (full: over
        # at the bell)
        if self.urgency is not None and not self.urgency_frozen:
            room = self._restroom_here()
            caught_short = room is not None and self._other_kinds(room.room_id)
            if caught_short:
                self.urgency.add_lasting(self.urgency.settings.caught_short_lasting)
            if self.felt is not None:  # G4-6: worse, better or to the brink; caught short, the brink
                self.felt.to_class(caught_short)
            self.urgency.add_lasting(self.urgency.settings.class_lasting)
            if self.urgency.check_failure():
                self.finish_attempt(FailureReason.URGENCY)
                return
        self.state = GameState.IN_CLASS
        self.class_left_s = CLASS_TIME_S

    def skip_break(self) -> None:
        """G1 (the pause menu): the rest of this break passed over."""
        if self.state in (GameState.PLAYING, GameState.PAUSED) and self.attempt is not None and self.attempt.active:
            self._to_class()

    def _next_break(self) -> None:
        """M5-3b (the user): the next break, as the first began but for the
        player's urgency, which stays as it was (G4-4: and what the class
        added, _to_class), and the people: the same, at their desks again."""
        player = self.player
        assert player is not None and player.class_number is not None
        rosters = self.school.rosters()
        self.school.clear()
        self.break_number += 1
        self.break_s = 0.0
        self.class_left_s = 0.0
        if self.attempt is not None:
            self.attempt.breaks = self.break_number
        self.bumps.clear()
        self.watch.clear()
        self.player_still_s = 0.0
        self.defecation = None  # G4-5a: not out by the bell: back at the desk as it is
        self.state = GameState.PLAYING
        self._start_at_desk(self.floor_plan)
        if self.school.stall_events is not None:
            self.school.stall_events.next_break(self.break_number)
        if self.npc_traffic:
            scene = self.current_scene
            assert isinstance(scene, FloorScene)
            self.school.start(
                scene.plans, scene.maps, self.rng, player.class_number, rosters or None,
                break_length_s=self.break_length_s, going_out=self.going_out,
            )

    @property
    def playing(self) -> bool:
        """Whether the game runs (not on the start screen, paused or over)."""
        return self.state is GameState.PLAYING

    @property
    def first_person_controls(self) -> bool:
        """Whether the player is seen and moved in first person (R1c): in
        the game, not on the start screen."""
        return self.first_person and isinstance(self.current_scene, PlayScene)

    def turn_view(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        """Turn with the arrow keys (R1c). Called once per drawn frame with
        real time, apart from the game's update, so the view also turns
        while the debug clock is paused."""
        if not self.first_person_controls:
            return
        turn = held(pressed_keys, pygame.K_RIGHT) - held(pressed_keys, pygame.K_LEFT)
        if turn:
            self._turn(turn * FP_TURN_DEG_S * max(0.0, dt))
        tilt = held(pressed_keys, pygame.K_UP) - held(pressed_keys, pygame.K_DOWN)
        if tilt:
            self._tilt(tilt * FP_PITCH_DEG_S * max(0.0, dt))

    def _turn(self, degrees: float) -> None:
        if (
            not self.first_person_controls
            or self.state is not GameState.PLAYING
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
        class_number = START_CLASSES[gender]
        self.character_session = CharacterSession(gender, class_number)
        self.attempt = None
        self.start_new_attempt()

    def start_new_attempt(self) -> None:
        if self.character_session is None:
            raise RuntimeError("Cannot start an attempt without a character session")
        if self.attempt is not None and self.attempt.active:
            raise RuntimeError("Cannot replace an active attempt")

        self.school.clear()
        self.character_session.attempts_started += 1
        self.attempt = Attempt(self.character_session.attempts_started)
        # P3-24: walking and running as fast as the player does on the big map.
        self.urgency = UrgencySystem(urgency_settings(self.break_length_s))
        self.felt = FeltUrgency(self._felt_rng())
        self.rewards = Rewards()
        self.bumped_since = False
        self.knocked_since = []
        self.bumped_people_since = []
        self.tried_since = []
        self.barged_since = []
        self.poop_found = set()
        self.sneaking = False
        self.defecation = None
        self.sneak_out_of = None
        gender = self.character_session.gender
        class_number = self.character_session.class_number
        player = Player(*classroom_spawn(class_number))
        player.gender = gender
        player.class_number = class_number
        player.classroom = f"{class_number}班"
        player.color = (55, 105, 190) if gender == "male" else (190, 75, 125)
        self.player = player
        self.floor = HOME_FLOOR
        self.break_number, self.break_s, self.class_left_s = 1, 0.0, 0.0
        self.bumps.clear()
        self.watch.clear()
        self.player_still_s = 0.0
        self.failure_reason = None
        self.ending_left_s = 0.0
        self.last_place = None
        self.mouse_position = (-1, -1)
        self.state = GameState.PLAYING
        self._start_at_desk(self.floor_plan)
        self.school.stall_events = self._stall_events(gender) if self.stall_troubles else None
        if self.npc_traffic:
            scene = self.current_scene
            assert isinstance(scene, FloorScene)
            self.school.start(
                scene.plans, scene.maps, self.rng, player.class_number,
                break_length_s=self.break_length_s, going_out=self.going_out,
            )
        if self.intro:  # G2: the loading screen first
            self.state = GameState.LOADING
            self.intro_s, self.intro_skipped = 0.0, False

    def _felt_rng(self) -> Random:
        """G4-6: the felt urgency's own random numbers, from the game's
        (which are left as they are)."""
        peek = Random()
        peek.setstate(self.rng.getstate())
        return Random(f"felt-{peek.random()}")

    def _stall_events(self, gender: str) -> StallEvents:
        """B3-1: this attempt's stalls out of use, from random numbers of
        its own (the game's left as they are), from the first break."""
        peek = Random()
        peek.setstate(self.rng.getstate())
        kind = "mens" if gender == "male" else "womens"
        events = StallEvents(peek.random(), gender, restroom_id(kind, HOME_FLOOR))
        events.next_break(1)
        return events

    def _start_at_desk(self, plan: FloorPlan) -> None:
        """M1b: at the player's desk on a floor of the big map, facing the
        blackboard, at real speeds and with a person's body."""
        player = self.player
        assert player is not None and player.class_number is not None
        self.floor = plan.floor
        self.current_scene = FloorScene(self, player, plan)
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
        self._keep_record(False, reason.value)
        self.failing_s = CAUGHT_S if reason is FailureReason.CAUGHT else FAILING_S
        self.ending_left_s = self.failing_s
        self.state = GameState.FAILING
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
        self.rewards.achievements.won(self.break_number, self.break_left_s, self.break_s)  # G4-8
        self._keep_record(True, None)
        self.ending_left_s = CHEER_S + RESULTS_S  # G5-3: cheered first
        self.state = GameState.SUCCESS
        return True

    def _keep_record(self, succeeded: bool, reason: str | None) -> None:
        """G1: on the leaderboard, at which second of which break it ended."""
        assert self.attempt is not None and self.character_session is not None
        self.attempt.breaks, self.attempt.break_s = self.break_number, self.break_s
        record = new_record(succeeded, reason, self.break_number, self.break_s, self.character_session.gender)
        self.last_place = self.leaderboard.add(record)

    @property
    def cheering(self) -> bool:
        """G5-3: a success cheered (CHEER_S), the results not yet shown."""
        return self.state is GameState.SUCCESS and self.ending_left_s > RESULTS_S + 1e-9

    def change_character(self) -> None:
        self.school.clear()
        self.character_session = None
        self.attempt = None
        self.failure_reason = None
        self.ending_left_s = 0.0
        self.player = None
        self.floor = HOME_FLOOR
        self.urgency = None
        self.felt = None
        self.defecation = None
        self.sneak_out_of = None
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

    def _update_restrooms(self, dt: float) -> None:
        """Keep every restroom running, including the ones not on screen."""
        scene = self.current_scene
        shown = scene if isinstance(scene, PlayScene) else None
        player = self.player
        self.school.update(
            dt,
            shown=None if shown is None else shown.stall_manager,
            bodies=self.bodies,
            player_at=None if player is None else player.rect.center,
            player_reserves=(lambda stall: False) if shown is None else shown.is_reserved_by_player,
        )

    def bodies(self) -> Bodies:
        """Who is where this frame (the school's NPCs and the player)."""
        player = self.player
        return self.school.bodies(
            self.player_location(),
            (lambda: player.rect) if player is not None else None,
            self.player_still_s,
        )

    def player_eye(self) -> tuple[int, tuple[float, float], float] | None:
        """M5-4a: the floor of the big map the player is on, where they
        stand and which way they look (degrees); None off the big map."""
        scene = self.current_scene
        if self.player is None or not isinstance(scene, FloorScene):
            return None
        return scene.floor, self.player.rect.center, self.player.yaw_deg

    def player_sees(self, floor: int, person: tuple[float, float]) -> bool:
        """M4-2: whether the player sees someone standing at ``person`` on
        ``floor`` of the big map."""
        scene = self.current_scene
        if self.player is None or not isinstance(scene, FloorScene) or scene.floor != floor:
            return False
        player = self.player
        return sees(player.rect.center, player.yaw_deg, person, scene.plan.map.walls)

    def player_bumped(self, npcs: Sequence[NPC], *, running: bool = False) -> list[str]:
        """The player just walked into ``npcs`` (07C-3): each new bump makes
        the NPC say something, adds temporary urgency (more when running)
        and leaves the player reeling for a moment. Returns what was said.

        Only a new bump counts: pushing on against someone does nothing
        more, and an NPC that just reacted lets it go for a moment.
        """
        reacted = self.bumps.react(npcs)
        lines = [npc.BUMP_LINE for npc in reacted]
        if lines:
            self.bumped_since = True  # G4-8
            self.bumped_people_since += [pupil_of(npc) for npc in reacted]
            if self.urgency is not None:
                settings = self.urgency.settings
                self.urgency.add_temporary(
                    settings.bump_running_penalty
                    if running
                    else settings.bump_walking_penalty
                )
            self._felt_bump()
            if self.player is not None:  # (B8.1, the user: no knock back, as 07C-3)
                self.player.stagger(BUMP_STAGGER_S)
        return lines

    def player_shoved(self) -> None:
        """P2-5: shoved aside, roughly, for trying to cut in: the urgency
        walking into someone costs (not a bump: no achievement counts it)."""
        if self.urgency is not None:
            self.urgency.add_temporary(self.urgency.settings.bump_walking_penalty)
        self._felt_bump()

    def player_hit_wall(self, hitting: bool, *, running: bool = False) -> bool:
        """M1c-7b (the user): the player walking into a wall (``hitting``,
        Player.hit_wall) adds temporary urgency, more when running; only a
        new hit counts (Bumps.hit_wall). Returns whether it did."""
        counts = self.bumps.hit_wall(hitting)
        if counts and self.urgency is not None:
            settings = self.urgency.settings
            self.urgency.add_temporary(settings.wall_running_penalty if running else settings.wall_walking_penalty)
        if counts:
            self.bumped_since = True  # G4-8
            self._felt_bump()
        return counts

    def _felt_bump(self) -> None:
        """G4-6: a bump that counts shoots the felt urgency up."""
        if self.felt is not None and not self.urgency_frozen and self.state is GameState.PLAYING:
            self.felt.bumped()

    def player_location(self) -> str | None:
        if self.player is None:
            return None
        if isinstance(self.current_scene, PlayScene):
            return self.current_scene.stall_manager.restroom_id
        return None

def _within(bounds, point) -> bool:
    x, y, width, height = bounds
    return x <= point[0] < x + width and y <= point[1] < y + height


# 07A-2, M4-4.1 (the user: boys in 2-3, girls in 2-4): each gender's class.
START_CLASSES = {"male": 3, "female": 4}


def _home_plan() -> FloorPlan:
    return floor_plan(HOME_FLOOR)


# G1: choosing, left to right (the user): the way out, the men's, the
# women's, the leaderboard (G3 draws them; here where they are).
CHOICES = ("exit", "male", "female", "board")
# G3: where they are on the choosing screen (menu3d draws them there), left
# to right: the way out's door, the boys' and the girls' restrooms' doors,
# the notice board on the wall.
CHOICE_RECTS = {
    "exit": (151, 222, 168, 298),
    "male": (421, 222, 168, 298),
    "female": (691, 222, 168, 298),
    "board": (935, 250, 220, 165),
}


class StartScene:
    def __init__(self, manager: SceneManager) -> None:
        self.manager = manager
        self.selected = "male"
        self.board_open = False  # G1: the leaderboard, large
        self.buttons = {choice: pygame.Rect(CHOICE_RECTS[choice]) for choice in CHOICES}

    def handle_event(
        self,
        event: pygame.event.Event,
        logical_mouse_position: tuple[int, int] | None = None,
    ) -> None:
        clicked = event.type == pygame.MOUSEBUTTONDOWN and event.button == 1
        if self.board_open:
            if clicked or event.type == pygame.KEYDOWN:
                self.board_open = False
            return
        if event.type == pygame.KEYDOWN:
            index = CHOICES.index(self.selected)
            if event.key in (pygame.K_a, pygame.K_LEFT):
                self.selected = CHOICES[max(0, index - 1)]
            elif event.key in (pygame.K_d, pygame.K_RIGHT):
                self.selected = CHOICES[min(len(CHOICES) - 1, index + 1)]
            elif event.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.choose(self.selected)
            return
        if not clicked:
            return
        position = logical_mouse_position if logical_mouse_position is not None else event.pos
        choice = self.choice_at(position)
        if choice is not None:
            self.selected = choice
            self.choose(choice)

    def choice_at(self, position) -> str | None:
        for choice, button in self.buttons.items():
            if button.collidepoint(position):
                return choice
        return None

    def choose(self, choice: str) -> None:
        if choice == "exit":
            self.manager.quit_requested = True
        elif choice == "board":
            self.board_open = True
        else:
            self.manager.start_new_character(choice)

    def update(self, dt: float, pressed_keys: Sequence[bool]) -> None:
        """G1: the pointer over one of them chooses it (not yet taken)."""
        if not self.board_open:
            choice = self.choice_at(self.manager.mouse_position)
            if choice is not None:
                self.selected = choice
