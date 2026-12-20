"""R1d-3b: V5 runs NPCs (RestroomTraffic), after the user's flow sketch
(docs/art_references/V5動線圖.jpg).

In by the right half of the entrance and round the screen wall to the look
point, where the stalls are first seen and one is picked; along under the
lines' tails and up a line, to its tail or, the line empty, to the door.
Out of a stall down beside its own line, along the bottom of the room and
out by the left half of the entrance.
"""

import math
from collections import defaultdict
from random import Random

import pygame
import pytest

from collision import Bodies
from game_map import GameMap
from layout_prototypes import BODIES, LAYOUTS_BY_NAME, SPEED_SCALE
from npc import NPC, MaleNormalStudent
from npc_trip import TripPhase
from restroom_layout import TailJoinLayout
from game_map import update_stall_doors
from stall_queue import PLAYER
from stall_manager import StallManager
from line_walking import MOVE_UP_AFTER, MOVE_UP_PACE, LineWalking
from restroom_traffic import RestroomTraffic
from stall_lines import MOVE_UP_GRACE_S, PLAYER_HOLD_S, PLAYER_SPOT_RADIUS
from traffic_settings import traffic_settings

V5 = LAYOUTS_BY_NAME["V5"]
ROOM = V5.room_id
WAYS: TailJoinLayout = V5.map.npc_layout
OFFSET = (1000, 700)
TOLERANCE = 0.01
FRAME = 1 / 60


@pytest.fixture(autouse=True)
def initialize_pygame() -> None:
    pygame.init()


class _Run:
    """V5's traffic on its own (no scene), the restroom moved by ``offset``."""

    def __init__(self, seed: int, offset=(0, 0), *, populate: bool = True) -> None:
        dx, dy = offset
        self.offset = offset
        self.map = V5.map.translated(dx, dy)
        self.stalls = StallManager.from_map_data(self.map)
        self.traffic = RestroomTraffic(
            self.stalls,
            Random(seed),
            traffic_settings(ROOM),
            layout=self.map.npc_layout,
            bodies=BODIES,
            speed_scale=SPEED_SCALE,
        )
        if populate:
            self.traffic.populate_initial()
        self.game_map = GameMap(self.map, self.stalls)
        self.maps = {ROOM: self.game_map}  # (RF-3a: on its own, nobody is in a hallway)
        # The player standing in the restroom (a rect), if anywhere.
        self.player: pygame.Rect | None = None

    def bodies(self) -> Bodies:
        walkers = {trip.npc: trip.walker for trip in self.traffic.trips}
        player = self.player
        if player is None:
            return Bodies(walkers.keys(), None, None, walkers.get, self.maps)
        return Bodies(walkers.keys(), ROOM, lambda: player, walkers.get, self.maps)

    def step(self) -> None:
        self.traffic.update(FRAME, bodies=self.bodies())
        update_stall_doors(
            self.game_map,
            FRAME,
            (self.traffic.restroom_rects(), self.traffic.doors_held_open()),
        )

    def stall(self, index: int):
        return list(self.stalls.stalls.values())[index]

    def queue(self, index: int):
        return self.traffic.queue_for(self.stall(index))


def _here(trip) -> tuple[float, float]:
    return (trip.npc.position.x, trip.npc.position.y)


# --- The ways ---------------------------------------------------------------------------


def _walker_at(run: _Run, point) -> object:
    trip = run.traffic.new_trip()
    trip.npc.place(ROOM, point)
    return trip


def test_every_way_can_be_walked_by_a_persons_body() -> None:
    """From the look point to each door and to each place in each line
    (up the line, or up beside it to cut in), and out from each door: clear
    of walls, fixtures and partitions all the way, turned to each stretch."""
    run = _Run(1, populate=False)
    traffic = run.traffic
    bodies = run.bodies()
    look = WAYS.look_point

    def clear(trip, route) -> bool:
        bodies.include(trip.npc)
        return bodies.path_clear(trip.npc, [pygame.Vector2(p) for p in [_here(trip), *route]])

    entering = _walker_at(run, WAYS.entry)
    assert clear(entering, list(WAYS.way_in))
    for index in range(3):
        stall, queue = run.stall(index), run.queue(index)
        trip = _walker_at(run, look)
        assert clear(trip, traffic.routes.to_door(_here(trip), stall)), stall.stall_id
        foot = traffic.routes.to_line(trip.npc, queue, 0, None)
        for place in range(queue.capacity):
            assert clear(trip, [*foot, queue.line.place(place)]), (stall.stall_id, place)
        # Cutting in: up beside the line, then into the place.
        line = queue.line
        beside = line.point(line.along(foot[-1]), line.across(foot[-1]) + line.approach_offset)
        for place in range(queue.capacity):
            spot = line.place(place)
            up = line.point(line.along(spot), line.across(beside))
            assert clear(trip, [*foot, beside, up, spot]), (stall.stall_id, place)
        leaving = _walker_at(run, stall.interaction_point)
        route = traffic.routes.out(_here(leaving))
        assert route[-1] == WAYS.exit
        assert clear(leaving, route), stall.stall_id


def _samples(points) -> list[pygame.Vector2]:
    out = []
    for start, end in zip(points, points[1:]):
        a, b = pygame.Vector2(start), pygame.Vector2(end)
        steps = max(1, round(a.distance_to(b)))
        out += [a.lerp(b, step / steps) for step in range(steps + 1)]
    return out


def test_the_ways_in_and_out_along_the_bottom_never_meet() -> None:
    """At least a body's width apart all the way (a man's shoulders)."""
    way_in = [WAYS.entry, *WAYS.way_in, WAYS.in_lane.end]
    way_out = [WAYS.out_lane.end, WAYS.out_lane.start, WAYS.exit]
    shoulders = max(across for across, _ in BODIES.values())
    nearest = min(a.distance_to(b) for a in _samples(way_in) for b in _samples(way_out))
    assert nearest >= shoulders


# --- Behaviour ----------------------------------------------------------------------------


def _until(run: _Run, done, seconds: float, each=None) -> bool:
    for _ in range(round(seconds * 60)):
        run.step()
        if each is not None:
            each()
        if done():
            return True
    return False


def test_an_npc_picks_its_stall_only_at_the_look_point(monkeypatch) -> None:
    run = _Run(2, populate=False)
    run.traffic.stop_arrivals()
    picked_at = []
    original = RestroomTraffic._head_for_a_stall

    def head_for_a_stall(self, trip, is_reserved):
        picked_at.append(_here(trip))
        original(self, trip, is_reserved)

    monkeypatch.setattr(RestroomTraffic, "_head_for_a_stall", head_for_a_stall)
    trip = run.traffic.send_in()
    assert _until(run, lambda: trip.phase is not TripPhase.TO_RESTROOM, 10)
    assert picked_at[0] == WAYS.look_point


def test_joining_a_line_it_comes_up_it_from_the_tail(monkeypatch) -> None:
    # At the tail (cutting in comes up beside the line: tested above).
    monkeypatch.setattr(NPC, "decides_to_cut_in", lambda self, rng: False)
    run = _Run(1, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    for index, waiting in enumerate((2, 3, 3)):
        traffic.place_in_stall(run.stall(index), 300)
        traffic.place_in_line(run.stall(index), waiting)
    queue = run.queue(0)
    trip = traffic.send_in()
    nearest_the_door = []
    assert _until(run, lambda: trip.phase is TripPhase.QUEUED, 10)
    assert queue.position_of(trip.npc) == 2
    spot = queue.spot(2)
    line = queue.line

    def track() -> None:
        nearest_the_door.append(line.along(_here(trip)))

    assert _until(run, lambda: _here(trip) == spot, 15, track)
    # Never nearer the door than its own place: it never went round the
    # front of the line.
    assert min(nearest_the_door) >= line.along(spot) - 1


def test_with_its_line_empty_it_walks_straight_up_it_to_the_door() -> None:
    run = _Run(3, populate=False)
    run.traffic.stop_arrivals()
    trip = run.traffic.send_in()
    assert _until(run, lambda: trip.phase is TripPhase.TO_STALL, 10)
    stall = trip.stall
    line = stall.queue_line
    column = line.across(stall.interaction_point)
    tail = line.along(line.place(line.capacity - 1))
    off_the_column = []

    def track() -> None:
        here = _here(trip)
        if trip.phase is TripPhase.TO_STALL and line.along(here) < tail:
            off_the_column.append(abs(line.across(here) - column))

    assert _until(run, lambda: trip.phase is TripPhase.OPENING_DOOR, 10, track)
    assert off_the_column and max(off_the_column) <= 1


def test_with_the_way_in_taken_it_comes_in_by_the_way_out() -> None:
    # R1d-3c-1.1: the player stands between the entry and the look point;
    # the stalls can be seen from the way out level with it as well.
    run = _Run(3, populate=False)
    run.traffic.stop_arrivals()
    run.player = pygame.Rect(0, 0, 25, 13)
    run.player.center = (375, 500)
    trip = run.traffic.send_in()
    picked_at = []
    touched = []

    def track() -> None:
        if trip.npc.location == ROOM:
            touched.append(trip.npc.rect.colliderect(run.player))
            if trip.phase is TripPhase.TO_RESTROOM:
                picked_at[:] = [_here(trip)]

    assert _until(run, lambda: trip.phase not in (TripPhase.TO_RESTROOM,), 10, track)
    assert abs(WAYS.out_lane.offset(picked_at[0])) <= 1
    assert not any(touched)
    assert _until(run, lambda: trip.phase is TripPhase.OPENING_DOOR, 10, track)


def test_choosing_on_the_way_out_it_walks_along_it_to_its_line() -> None:
    run = _Run(3, populate=False)
    run.traffic.stop_arrivals()
    trip = run.traffic.send_in()
    spot = WAYS.out_lane.level_with(WAYS.look_point)
    trip.npc.place(ROOM, spot)
    stall = run.stall(2)
    route = run.traffic.routes.to_door(_here(trip), stall)
    line = stall.queue_line
    assert route == [
        WAYS.out_lane.level_with(line.point(line.along(spot), line.across(stall.interaction_point))),
        stall.interaction_point,
    ]


@pytest.mark.parametrize("index", [0, 1, 2])
def test_out_of_a_stall_it_goes_down_beside_its_own_line(index) -> None:
    run = _Run(4, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    stall = run.stall(index)
    trip = traffic.place_in_stall(stall, 0.5)
    traffic.place_in_line(stall, 3)
    gap = WAYS.gap_for(stall.stall_id)
    line = stall.queue_line
    head, tail = line.place(0), line.place(line.capacity - 1)
    off_the_gap = []

    def track() -> None:
        here = _here(trip)
        if (
            trip.phase is TripPhase.TO_EXIT
            and trip.npc.location == ROOM
            and line.along(head) <= line.along(here) <= line.along(tail)
        ):
            off_the_gap.append(abs(gap.offset(here)))

    assert _until(run, lambda: trip not in traffic.trips, 20, track)  # (RF-3a: out, it is gone)
    assert off_the_gap and max(off_the_gap) <= 1


def test_held_up_in_its_line_by_a_later_joiner_ahead_it_lets_them_go_first() -> None:
    """Joined first but came up the line second: no way past the one ahead,
    so they swap places in the line (whoever got there first is ahead)."""
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    stall = run.stall(1)
    traffic.place_in_stall(stall, 300)
    queue = run.queue(1)
    line = queue.line
    first, second = traffic.new_trip(), traffic.new_trip()
    for trip, place in ((first, 3.5), (second, 1.5)):
        queue.join(trip.npc)
        trip.queue = queue
        trip.npc.place(ROOM, line.point(line.along(line.place(0)) + place * line.spacing, line.across(line.head)))
        trip._phase = TripPhase.QUEUED
    assert _until(
        run,
        lambda: _here(second) == queue.spot(0) and _here(first) == queue.spot(1),
        5,
    )
    assert queue.members == (second.npc, first.npc)


def _at_the_foot_of_its_line_behind_the_player():
    """The only one in line for an occupied stall, standing a place below
    the line's last place, with the player in the column between."""
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    stall = run.stall(1)
    traffic.place_in_stall(stall, 300)
    queue = run.queue(1)
    line = queue.line
    trip = traffic.new_trip()
    queue.join(trip.npc)
    trip.queue = queue
    head = line.along(line.place(0))
    trip.npc.place(ROOM, line.point(head + 4 * line.spacing, line.across(line.head)))
    trip._phase = TripPhase.QUEUED
    run.player = pygame.Rect(0, 0, 25, 13)
    run.player.center = line.point(head + 2 * line.spacing, line.across(line.head))
    return run, trip, queue


def test_from_the_foot_of_its_line_it_walks_up_round_whoever_is_in_the_way() -> None:
    """R1d-3c-1.1: up its line from the foot it walks like anywhere else
    (round the player standing in the column), not one place at a time."""
    run, trip, queue = _at_the_foot_of_its_line_behind_the_player()
    touched = []
    assert _until(
        run,
        lambda: _here(trip) == queue.spot(0),
        8,
        lambda: touched.append(trip.npc.rect.colliderect(run.player)),
    )
    assert not any(touched)


def test_moving_up_one_place_at_a_time_it_would_wait_behind_the_player(monkeypatch) -> None:
    monkeypatch.setattr(LineWalking, "walk_up_to_the_line", lambda self, trip: None)
    run, trip, queue = _at_the_foot_of_its_line_behind_the_player()
    assert not _until(run, lambda: _here(trip) == queue.spot(0), 8)


# --- Moving up in line (R1d-3c-2a) ---------------------------------------------------------


def _player_in_line_between_two():
    """An occupied stall's line: an NPC first, the player second (standing
    at their place, as a rect), an NPC third."""
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    traffic.place_in_stall(run.stall(1), 300)
    queue = run.queue(1)
    first, last = traffic.new_trip(), traffic.new_trip()
    queue.join(first.npc)
    queue.join(PLAYER)
    queue.join(last.npc)
    for trip, index in ((first, 0), (last, 2)):
        trip.queue = queue
        trip.npc.place(ROOM, queue.spot(index))
        trip._phase = TripPhase.QUEUED
    run.player = pygame.Rect(0, 0, 25, 13)
    run.player.center = queue.spot(1)
    return run, queue, last


def _step_with_player(run, seconds, each=None) -> None:
    for _ in range(round(seconds * 60)):
        run.traffic.update_player(run.player.center)
        run.step()
        if each is not None:
            each()


def test_a_player_a_little_out_of_line_keeps_their_place_for_a_moment() -> None:
    run, queue, last = _player_in_line_between_two()
    run.player.move_ip(30, 0)  # out of the strip counted as the line
    _step_with_player(run, PLAYER_HOLD_S - 0.1)
    assert queue.position_of(PLAYER) == 1
    run.player.move_ip(-30, 0)  # back in: still second
    _step_with_player(run, 0.5)
    assert queue.position_of(PLAYER) == 1
    assert _here(last) == queue.spot(2)


def test_staying_out_of_line_the_player_leaves_it() -> None:
    run, queue, last = _player_in_line_between_two()
    run.player.move_ip(30, 0)
    _step_with_player(run, PLAYER_HOLD_S + 0.1)
    assert PLAYER not in queue
    # Well away from the line, or in another line, they leave it at once.
    for away in ((0, 200), (60, 0)):
        run, queue, _ = _player_in_line_between_two()
        run.player.move_ip(*away)
        _step_with_player(run, 0.1)
        assert PLAYER not in queue


def test_out_of_line_but_still_in_the_way_the_player_is_not_pressed_against() -> None:
    # R1d-3c-2a (the user's manual test): a little to the side the player
    # was taken out of the line, and the one behind moved up into them,
    # pushing against them for as long as they stood there.
    run, queue, last = _player_in_line_between_two()
    run.player.move_ip(22, 0)
    pressed = []
    _step_with_player(run, 4.0, lambda: pressed.append(last.walker.blocked_by is PLAYER))
    assert PLAYER not in queue
    assert not any(pressed)
    assert _here(last) == queue.spot(2) or queue.line.along(_here(last)) > queue.line.along(queue.spot(1)) + 20


def test_well_out_of_the_way_the_one_behind_moves_up() -> None:
    run, queue, last = _player_in_line_between_two()
    run.player.move_ip(40, 0)
    _step_with_player(run, PLAYER_HOLD_S + 2.5)
    assert _here(last) == queue.spot(1)


def test_bumping_into_the_player_moving_up_it_goes_back_to_its_place() -> None:
    run, queue, last = _player_in_line_between_two()
    beside = run.player.center
    run.player.move_ip(0, 200)
    line = queue.line
    started = line.along(queue.spot(2))
    _step_with_player(run, 0.1)
    assert PLAYER not in queue

    def moved_on() -> bool:
        return line.along(_here(last)) < started - 6

    for _ in range(5 * 60):
        _step_with_player(run, FRAME)
        if moved_on():
            break
    assert moved_on()
    run.player.center = beside  # steps back in front of it
    touched = []
    _step_with_player(run, 3.0, lambda: touched.append(last.npc.rect.colliderect(run.player)))
    assert _here(last) == queue.spot(2)
    assert not any(touched[60:])


def test_backed_off_it_moves_up_once_the_player_is_back_at_their_own_place() -> None:
    # R1d-3c-2e (the user's screenshots): backed off, it waited for nobody
    # to stand a place ahead of its own place too, which is the player's
    # own place: it never moved up again.
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    traffic.place_in_stall(run.stall(1), 300)
    queue = run.queue(1)
    line = queue.line
    run.player = pygame.Rect(0, 0, 25, 13)
    run.player.center = queue.spot(0)
    traffic.update_player(run.player.center)
    trip = traffic.new_trip()
    queue.join(trip.npc)
    trip.queue = queue
    trip._phase = TripPhase.QUEUED
    trip.npc.place(ROOM, line.place(2))
    _step_with_player(run, 0.4)
    run.player.center = line.place(1)  # steps back in front of it on its way
    _step_with_player(run, 0.5)
    assert trip in traffic.line_walking._backing
    run.player.center = queue.spot(0)  # back at their own place
    touched = []
    _step_with_player(run, 4.0, lambda: touched.append(trip.npc.rect.colliderect(run.player)))
    assert queue.members == (PLAYER, trip.npc)
    assert math.dist(_here(trip), queue.spot(1)) < 1
    assert not any(touched)


def test_behind_a_player_a_little_back_in_their_circle_it_stops_and_stays() -> None:
    # R1d-3c-2e.1 (the user's manual test): stopping a place behind them
    # counted as the player stepping in ahead: back, up, back again, and
    # the one who came after it was held up.
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    traffic.place_in_stall(run.stall(1), 300)
    queue = run.queue(1)
    line = queue.line
    run.player = pygame.Rect(0, 0, 25, 13)
    run.player.center = line.point(line.along(queue.spot(0)) + 10, line.across(queue.spot(0)))
    traffic.update_player(run.player.center)
    first, second = traffic.new_trip(), traffic.new_trip()
    for trip, place in ((first, 2), (second, 3)):
        queue.join(trip.npc)
        trip.queue = queue
        trip._phase = TripPhase.QUEUED
        trip.npc.place(ROOM, line.place(place))
    backed = []
    _step_with_player(run, 6.0, lambda: backed.append(first in traffic.line_walking._backing))
    assert not any(backed)
    assert queue.members == (PLAYER, first.npc, second.npc)
    assert line.along(_here(first)) == line.along(run.player.center) + line.spacing
    assert line.along(_here(second)) == line.along(_here(first)) + line.spacing


def _backing_off_from(run, queue, trip, player_at):
    """``trip`` moving up from a place behind its own; the player steps in
    front of it (at ``player_at``) on its way and it backs off."""
    traffic = run.traffic
    run.player = pygame.Rect(0, 0, 25, 13)
    run.player.center = (150, 450)
    for _ in range(round(0.4 * 60)):
        traffic.update_player(None)
        run.step()
    run.player.center = player_at
    for _ in range(60):
        run.step()
        if trip in traffic.line_walking._backing:
            return
    raise AssertionError("it did not back off")


def _turns(points) -> int:
    moves = [b - a for a, b in zip(points, points[1:])]
    return sum(1 for a, b in zip(moves, moves[1:]) if a.length() > 0.05 and b.length() > 0.05 and a.dot(b) < 0)


def _until_at_its_place(run, queue, trip, seconds):
    seen = []
    for _ in range(round(seconds * 60)):
        run.traffic.update_player(None)
        run.step()
        seen.append(pygame.Vector2(trip.npc.position))
    return seen


def test_backing_off_where_someone_has_moved_up_it_waits_where_it_is() -> None:
    # R1d-3c-2e.1 (the user's manual test): backing off to where it stood,
    # taken meanwhile by the one behind, it never got there, pressed against
    # them for good and never moved up again.
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    traffic.place_in_stall(run.stall(1), 300)
    queue = run.queue(1)
    line = queue.line
    traffic.place_in_line(run.stall(1), 1)
    trip, behind = traffic.new_trip(), traffic.new_trip()
    for npc_trip in (trip, behind):
        queue.join(npc_trip.npc)
        npc_trip.queue = queue
        npc_trip._phase = TripPhase.QUEUED
    trip.npc.place(ROOM, line.place(2))
    behind.npc.place(ROOM, line.place(3))
    _backing_off_from(run, queue, trip, line.place(1))
    behind.npc.place(ROOM, line.place(2))  # moved up into where it stood
    held = []
    for _ in range(120):  # the player still in its place: it stands
        run.step()
        held.append(pygame.Vector2(trip.npc.position))
    assert _turns(held) <= 1
    assert held[30].distance_to(held[-1]) < 0.5
    run.player = None  # gone
    seen = _until_at_its_place(run, queue, trip, 5.0)
    assert trip not in traffic.line_walking._backing
    assert math.dist(_here(trip), queue.spot(1)) < 1
    assert _turns(seen) <= 2


def test_backing_off_no_further_than_a_place_behind_its_place() -> None:
    # The one ahead went in while it backed off: where it set off from was
    # two places back now, and walking up the line pulled it on again at
    # once (round the player, too).
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    traffic.place_in_stall(run.stall(1), 300)
    queue = run.queue(1)
    line = queue.line
    (head,) = traffic.place_in_line(run.stall(1), 1)
    trip = traffic.new_trip()
    queue.join(trip.npc)
    trip.queue = queue
    trip._phase = TripPhase.QUEUED
    trip.npc.place(ROOM, line.place(2))
    _backing_off_from(run, queue, trip, line.place(1))
    queue.remove(head.npc)  # gone (as if into the stall)
    traffic._trips.remove(head)
    seen = []
    for _ in range(90):
        run.step()
        seen.append(pygame.Vector2(trip.npc.position))
    assert _turns(seen) <= 2
    assert not trip.waypoints
    assert min(line.along(point) for point in seen) >= line.along(seen[0]) - 1  # not round the player
    furthest = max(line.along(seen[0]), line.along(queue.spot(0)) + line.spacing)
    assert max(line.along(point) for point in seen) <= furthest + 1  # nor back two places
    run.player = None
    _until_at_its_place(run, queue, trip, 5.0)
    assert math.dist(_here(trip), queue.spot(0)) < 1


def test_up_the_line_one_after_another_and_slowly() -> None:
    # Two a place behind their places: the second sets off only once the
    # first has moved half a place on, both at half their pace.
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    traffic.place_in_stall(run.stall(1), 300)
    queue = run.queue(1)
    line = queue.line
    front, back = traffic.new_trip(), traffic.new_trip()
    for trip, index in ((front, 0), (back, 1)):
        queue.join(trip.npc)
        trip.queue = queue
        trip.npc.place(ROOM, queue.spot(index + 1))
        trip._phase = TripPhase.QUEUED
    front_from = line.along(_here(front))
    back_from = line.along(_here(back))
    front_moved_when_back_set_off = None
    steps = []
    for _ in range(4 * 60):
        before = pygame.Vector2(front.npc.position)
        run.step()
        steps.append(front.npc.position.distance_to(before))
        if front_moved_when_back_set_off is None and line.along(_here(back)) < back_from - 0.5:
            front_moved_when_back_set_off = front_from - line.along(_here(front))
    assert _here(front) == queue.spot(0) and _here(back) == queue.spot(1)
    assert front_moved_when_back_set_off >= line.spacing * MOVE_UP_AFTER - 3
    assert max(steps) <= front.npc.walk_speed * MOVE_UP_PACE * FRAME + 0.01


# --- Finding a stall taken (R1d-3c-2b) --------------------------------------------------------


def _push_doors(lined_up_for: int | None):
    """Every stall taken behind a shut door, someone lined up for one if
    ``lined_up_for``; an NPC sent in. The stalls whose doors it went for,
    in turn, how far down it ever was once it had pushed the first, and the
    trip once it lined up."""
    run = _Run(3, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    for index in range(3):
        traffic.place_in_stall(run.stall(index), 300)
    if lined_up_for is not None:
        traffic.place_in_line(run.stall(lined_up_for), 1)
    for _ in range(60):
        run.step()
    trip = traffic.send_in()
    went_for: list = []
    lowest = []

    def track() -> None:
        if trip.stall is not None and (not went_for or went_for[-1] is not trip.stall):
            went_for.append(trip.stall)
        if went_for and went_for[0] in trip.known_taken:
            lowest.append(went_for[0].queue_line.along(_here(trip)))

    assert _until(run, lambda: trip.phase is TripPhase.QUEUED and trip.stall is None, 20, track)
    return run, went_for, max(lowest), trip


def test_found_taken_with_nobody_lined_up_it_tries_the_next_door_along_the_doors() -> None:
    run, went_for, lowest, trip = _push_doors(None)
    assert len(went_for) == 3 and len(set(went_for)) == 3
    # Never back down below the heads of the lines in between.
    head = went_for[0].queue_line
    assert lowest < head.along(head.head) - 10
    # Every door tried: it lines up for the last, right there.
    assert trip.queue is run.traffic.queue_for(went_for[-1])
    assert _until(run, lambda: _here(trip) == trip.queue.spot(0), 3)


def test_found_taken_with_someone_lined_up_elsewhere_it_lines_up_right_there() -> None:
    run, went_for, lowest, trip = _push_doors(2)
    assert len(went_for) == 1
    assert trip.queue is run.traffic.queue_for(went_for[0])
    assert trip.queue.position_of(trip.npc) == 0
    head = went_for[0].queue_line
    assert lowest <= head.along(head.head) + 1


# --- Changing its mind among the lines (R1d-3c-2c) ---------------------------------------


def _lines_of(run, lengths) -> None:
    for index, waiting in enumerate(lengths):
        run.traffic.place_in_stall(run.stall(index), 300)
        run.traffic.place_in_line(run.stall(index), waiting)
    for _ in range(30):
        run.step()


def test_changing_its_mind_among_the_lines_it_goes_straight_back_behind_a_longer_line() -> None:
    # Up the third column when its line formed: the shortest line is the
    # first, the second (longer) in between. Not down to the way in, but
    # back behind the second line's last one and over to its place.
    run = _Run(3, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    _lines_of(run, (1, 4, 2))
    middle = run.queue(1)
    last_of_middle = middle.line.along(middle.members[-1].position)
    trip = traffic.new_trip()
    trip.npc.place(ROOM, (496, 335))
    traffic._bodies = run.bodies()
    traffic._head_for_a_stall(trip, lambda stall: False)
    queue = trip.queue
    assert queue is run.queue(0)
    # The way planned crosses the middle column behind its last one.
    column = middle.line.across(middle.line.head)
    here = _here(trip)
    for start, end in zip([here, *trip.waypoints], trip.waypoints):
        a, b = middle.line.across(start) - column, middle.line.across(end) - column
        if a * b < 0:
            share = a / (a - b)
            along = middle.line.along(start) + share * (middle.line.along(end) - middle.line.along(start))
            assert along > last_of_middle + 6
    where = []
    assert _until(
        run,
        lambda: _here(trip) == queue.spot(queue.position_of(trip.npc)),
        15,
        lambda: where.append(_here(trip)),
    )
    assert max(y for _, y in where) < WAYS.in_lane.start[1] - 60
    crossing = [(x, y) for x, y in where if abs(middle.line.across((x, y)) - middle.line.across(middle.line.head)) <= 12]
    assert crossing and all(middle.line.along(point) > last_of_middle + 6 for point in crossing)


@pytest.mark.parametrize("seed", range(6))
def test_of_lines_as_short_it_joins_the_nearest(seed) -> None:
    run = _Run(seed, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    _lines_of(run, (1, 3, 1))
    trip = traffic.new_trip()
    trip.npc.place(ROOM, (520, 400))
    traffic._bodies = run.bodies()
    traffic._head_for_a_stall(trip, lambda stall: False)
    assert trip.queue is run.queue(2)


# --- Where the player may line up (R1d-3c-2d) -------------------------------------------------


def _lines_for_the_player():
    """Every stall taken, one waiting for the second: the player's circles."""
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    for index in range(3):
        traffic.place_in_stall(run.stall(index), 300)
    traffic.place_in_line(run.stall(1), 1)
    for _ in range(30):
        run.step()
    return run, traffic


def test_each_line_shows_the_player_its_next_place() -> None:
    run, traffic = _lines_for_the_player()
    traffic.update_player((150.0, 450.0))
    assert traffic.player_spots() == [queue.spot(len(queue)) for queue in traffic.queues]


def test_standing_in_a_line_off_its_circle_the_player_is_not_in_it() -> None:
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    line = queue.line
    # In the strip counted as the line, a place behind its next one.
    traffic.update_player(line.point(line.along(queue.spot(2)), line.across(line.head)))
    assert PLAYER not in queue
    traffic.update_player(queue.spot(1))
    assert queue.position_of(PLAYER) == 1


def test_in_line_the_circle_glows_behind_the_player_and_where_to_move_up_to() -> None:
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    traffic.update_player(queue.spot(1))
    # R1d-3c-2e (the user's manual test): the next place, behind the player.
    assert sorted(traffic.player_spots()) == sorted(other.spot(len(other)) for other in traffic.queues)
    assert queue.spot(1) not in traffic.player_spots()
    # The one ahead goes in: the place they left glows until stood on.
    ahead = queue.members[0]
    queue.remove(ahead)
    ahead.location = None  # gone (R1d-3c-2e.1: no circle on anyone)
    traffic.update_player(queue.spot(1))
    assert queue.spot(0) in traffic.player_spots()
    traffic.update_player(queue.spot(0))
    assert queue.spot(0) not in traffic.player_spots()
    assert queue.spot(1) in traffic.player_spots()


def test_the_circle_moves_on_only_once_someone_stands_in_it() -> None:
    # R1d-3c-2e: not as soon as an NPC picks the line on its way to it.
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    trip = traffic.new_trip()
    trip.npc.place(ROOM, (150.0, 450.0))
    queue.join(trip.npc)
    trip.queue = queue
    trip._phase = TripPhase.QUEUED
    run.step()
    assert queue.spot(1) in traffic.player_spots()
    trip.npc.place(ROOM, queue.spot(1))
    run.step()
    assert queue.spot(1) not in traffic.player_spots()
    assert queue.spot(2) in traffic.player_spots()


def test_into_the_circle_before_the_one_on_their_way_the_player_is_ahead() -> None:
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    trip = traffic.new_trip()
    trip.npc.place(ROOM, (150.0, 450.0))
    queue.join(trip.npc)
    trip.queue = queue
    trip._phase = TripPhase.QUEUED
    run.step()
    traffic.update_player(queue.spot(1))
    assert queue.position_of(PLAYER) == 1
    assert queue.position_of(trip.npc) == 2


def test_out_of_line_the_circle_glows_again() -> None:
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    traffic.update_player(queue.spot(1))
    traffic.update_player((150.0, 450.0))
    assert PLAYER not in queue
    assert queue.spot(1) in traffic.player_spots()


def test_into_another_lines_circle_the_player_moves_to_that_line() -> None:
    run, traffic = _lines_for_the_player()
    traffic.update_player(run.queue(1).spot(1))
    traffic.update_player(run.queue(2).spot(0))
    assert PLAYER not in run.queue(1)
    assert run.queue(2).position_of(PLAYER) == 0


def test_in_the_line_but_off_their_circle_the_player_gives_up_their_place() -> None:
    # R1d-3c-2e (the user's screenshots): a place back, still in the strip
    # counted as the line, the player stayed in it for good; the one
    # behind waited behind their place, and the line took up room for them.
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    behind = queue.members[0]
    traffic.update_player(queue.spot(1))
    queue.remove(behind)
    queue.join(behind)  # now behind the player
    traffic.take_player_notices()
    line = queue.line
    off = line.point(line.along(queue.spot(2)) + 10, line.across(line.head))
    assert queue.lane_contains(off)
    traffic.update_player(off)
    assert PLAYER in queue  # a moment to step back
    traffic._elapsed_s += PLAYER_HOLD_S + 0.1
    traffic.update_player(off)
    assert PLAYER not in queue
    assert traffic.take_player_notices() == [behind.MOVE_UP_LINE]


def test_the_one_ahead_gone_the_player_has_a_while_to_move_up() -> None:
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    traffic.update_player(queue.spot(1))
    queue.remove(queue.members[0])
    traffic.update_player(queue.spot(1))
    traffic._elapsed_s += MOVE_UP_GRACE_S - 0.1
    traffic.update_player(queue.spot(1))
    assert queue.position_of(PLAYER) == 0
    traffic._elapsed_s += 0.2
    traffic.update_player(queue.spot(1))
    assert PLAYER not in queue
    # Stepping up in time keeps it.
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    traffic.update_player(queue.spot(1))
    queue.remove(queue.members[0])
    traffic.update_player(queue.spot(1))
    traffic._elapsed_s += 1.0
    traffic.update_player(queue.spot(0))
    traffic._elapsed_s += MOVE_UP_GRACE_S
    traffic.update_player(queue.spot(0))
    assert queue.position_of(PLAYER) == 0


def _beside_their_place(queue, index):
    """A little off place ``index`` of ``queue``, still in its strip."""
    line = queue.line
    return line.point(line.along(queue.spot(index)), line.across(line.head) + PLAYER_SPOT_RADIUS + 4)


def test_away_with_nobody_behind_only_their_own_circle_glows_in_their_line() -> None:
    # R1d-3c-2e (the user's manual test): not two circles, one behind the other.
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    traffic.update_player(queue.spot(1))
    traffic.update_player(_beside_their_place(queue, 1))
    assert PLAYER in queue
    assert queue.spot(1) in traffic.player_spots()
    assert queue.spot(2) not in traffic.player_spots()
    # Someone standing behind them: both glow.
    (behind,) = traffic.place_in_line(run.stall(1), 1)
    run.step()
    assert queue.position_of(behind.npc) == 2
    assert queue.spot(1) in traffic.player_spots()
    assert queue.spot(3) in traffic.player_spots()


def test_the_last_circle_goes_only_once_someone_stands_in_it() -> None:
    # R1d-3c-2e.3 (the user's rule): the last place of a line, someone on
    # their way to it, still glows (the line was full as they set off); the
    # player standing in it first, the one on the way picks again.
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    traffic.place_in_line(run.stall(1), 2)
    for _ in range(30):
        run.step()
    assert len(queue) == 3
    walking = traffic.new_trip()
    walking.npc.place(ROOM, (150.0, 450.0))
    queue.join(walking.npc)
    walking.queue = queue
    walking._phase = TripPhase.QUEUED
    run.step()
    assert queue.is_full
    last = queue.line.place(3)
    assert last in traffic.player_spots()
    traffic.update_player(last)
    assert queue.position_of(PLAYER) == 3
    assert walking.npc not in queue
    assert walking.queue is not queue
    for _ in range(5):
        run.step()


def _cutting_in(run, queue, where):
    trip = run.traffic.new_trip()
    trip.npc.place(ROOM, where)
    assert queue.join(trip.npc, cut_in=True) == 0
    trip.queue = queue
    trip._phase = TripPhase.QUEUED
    return trip


def test_an_npc_cutting_in_squeezes_in_and_the_player_keeps_their_circle() -> None:
    # R1d-3c-2e (the user's rule): cutting in pushed everyone a place back,
    # the player off their circle and so out of the line.
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    traffic.update_player(queue.spot(1))
    mine = queue.spot(1)
    _cutting_in(run, queue, (150.0, 450.0))
    assert queue.squeezed
    for _ in range(3):
        traffic._elapsed_s += PLAYER_HOLD_S
        traffic.update_player(mine)
    assert queue.position_of(PLAYER) == 2
    assert queue.spot(2) == mine


def test_squeezing_in_an_npc_steps_in_sideways_facing_the_door() -> None:
    # R1d-3c-2e.3 (the user's rule): up beside the line facing the door, it
    # does not turn to step in (nor turn back once there): like a crab.
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    row = queue.line
    cutter = _cutting_in(run, queue, (150.0, 450.0))
    npc = cutter.npc
    sideways = 0.0
    for _ in range(60 * 20):
        was = pygame.Vector2(npc.position)
        run.step()
        if row.along(npc.position) <= row.along(queue.spot(1)):
            sideways += abs(row.across(npc.position) - row.across(was))
            assert not npc.lies_across
        if math.dist(npc.position, queue.spot(0)) < 1:
            break
    assert math.dist(npc.position, queue.spot(0)) < 1
    assert sideways > row.half_width
    assert not npc.lies_across


def test_someone_on_their_way_to_squeeze_in_holds_no_circle() -> None:
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    (waiting,) = queue.members
    cutter = _cutting_in(run, queue, (150.0, 450.0))
    run.step()
    assert queue.line.place(1) in traffic.player_spots()
    traffic.update_player(queue.line.place(1))
    assert queue.members == (cutter.npc, waiting, PLAYER)
    # Into a line of people all on their way: ahead of them, not of the
    # one squeezing in.
    other = run.queue(2)
    walking = traffic.new_trip()
    on_the_way = walking.npc
    on_the_way.place(ROOM, (150.0, 450.0))
    other.join(on_the_way)
    walking.queue = other
    walking._phase = TripPhase.QUEUED
    cutter = _cutting_in(run, other, (150.0, 450.0))
    run.step()
    traffic.update_player(other.line.place(0))
    assert other.members == (cutter.npc, PLAYER, on_the_way)


def test_once_the_one_squeezed_in_has_gone_in_nobody_moves_up() -> None:
    run = _Run(5, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    traffic.place_in_stall(run.stall(1), 1.0)
    queue = run.queue(1)
    (head,) = traffic.place_in_line(run.stall(1), 1)
    stood = _here(head)
    cutter = _cutting_in(run, queue, queue.line.place(0))
    cutter.npc.place(ROOM, queue.spot(0))
    moved = 0.0

    def watch() -> None:
        nonlocal moved
        moved = max(moved, math.dist(_here(head), stood))

    assert _until(run, lambda: cutter.phase is TripPhase.USING, 15.0, watch)
    assert _until(run, lambda: False, 2.0, watch) is False
    assert moved < 1.0
    assert queue.members == (head.npc,)
    # The one coming out went round them, not through them.
    assert traffic.pass_throughs == 0


def test_the_one_squeezed_in_going_in_is_no_moving_up_for_the_player() -> None:
    # The player's place does not move: no while on the place behind it.
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    traffic.update_player(queue.spot(1))
    cutter = _cutting_in(run, queue, (150.0, 450.0))
    back = queue.spot(3)  # a place behind theirs, in the strip
    traffic.update_player(back)
    queue.remove(cutter.npc)
    traffic.update_player(back)
    traffic._elapsed_s += PLAYER_HOLD_S + 0.1
    traffic.update_player(back)
    assert PLAYER not in queue


def _near(spots, point) -> bool:
    return any(math.dist(spot, point) < 0.01 for spot in spots)


def test_the_circle_waits_behind_someone_still_to_move_up() -> None:
    # R1d-3c-2e.1 (the user's screenshot): the line moves up at once, the
    # people in it a while later: the circle glowed on the one behind.
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    line = queue.line
    traffic.update_player(queue.spot(1))
    (behind,) = traffic.place_in_line(run.stall(1), 1)
    run.step()
    traffic.update_player((150.0, 450.0))  # out of the line
    assert queue.members[1] is behind.npc and _here(behind) == line.place(2)
    spots = traffic.player_spots()
    assert _near(spots, line.place(3)) and not _near(spots, line.place(2))
    traffic.update_player(line.place(3))
    assert queue.position_of(PLAYER) == 2


def test_with_the_one_ahead_still_to_move_up_the_players_place_is_behind_them() -> None:
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    line = queue.line
    (second,) = traffic.place_in_line(run.stall(1), 1)
    run.step()
    traffic.update_player(line.place(2))
    assert queue.position_of(PLAYER) == 2
    queue.remove(queue.members[0])  # the head goes in; the second not up yet
    traffic.update_player(line.place(2))
    spots = traffic.player_spots()
    assert not _near(spots, line.place(1))
    # The next place is behind theirs, not under them.
    assert _near(spots, line.place(3)) and not _near(spots, line.place(2))
    traffic._elapsed_s += MOVE_UP_GRACE_S + PLAYER_HOLD_S
    traffic.update_player(line.place(2))
    assert queue.position_of(PLAYER) == 1


def test_waiting_a_place_behind_the_one_ahead_an_npc_stands_in_line() -> None:
    run, traffic = _lines_for_the_player()
    queue = run.queue(1)
    line = queue.line
    (second,) = traffic.place_in_line(run.stall(1), 1)
    run.step()
    # The second held a place back by the player (not in the line) standing
    # in its place; a third comes up behind it, never to stand at its own.
    second.npc.place(ROOM, line.place(2))
    run.player = pygame.Rect(0, 0, 25, 13)
    run.player.center = line.place(1)
    third = traffic.new_trip()
    queue.join(third.npc)
    third.queue = queue
    third._phase = TripPhase.QUEUED
    third.npc.place(ROOM, line.place(3))
    for _ in range(30):
        run.step()
    assert _here(third) == line.place(3)
    assert _near(traffic.player_spots(), line.place(4))


def test_the_circle_waits_behind_someone_held_up_past_the_end_of_the_line() -> None:
    # R1d-3c-2e.2: held up two places back (by the player standing in the
    # way, say), the last of the line stood past its strip and did not
    # count: the circle fell on the one ahead of them and was not drawn.
    run, traffic = _lines_for_the_player()
    queue = run.queue(2)
    line = queue.line
    trips = traffic.place_in_line(run.stall(2), 3)
    run.step()
    trips[1].npc.place(ROOM, line.place(3))
    trips[2].npc.place(ROOM, line.place(4))
    assert not queue.lane_contains(line.place(4))
    assert _near(traffic.player_spots(), line.place(5))


def test_a_circle_is_not_drawn_on_someone_on_their_way_into_it() -> None:
    run, traffic = _lines_for_the_player()
    queue = run.queue(2)
    trip = traffic.new_trip()
    queue.join(trip.npc)
    trip.queue = queue
    trip._phase = TripPhase.QUEUED
    line = queue.line
    trip.npc.place(ROOM, line.point(line.along(queue.spot(0)) + 12, line.across(queue.spot(0))))
    assert queue.spot(0) not in traffic.player_spots()


def test_the_head_waits_while_someone_is_between_it_and_the_door() -> None:
    run = _Run(6, populate=False)
    traffic = run.traffic
    stall = run.stall(0)
    queue = run.queue(0)
    head = traffic.new_trip()
    head.npc.place(ROOM, queue.spot(0))
    head.stall = stall
    head.waypoints = [stall.interaction_point]
    out = _walker_at(run, stall.interaction_point)
    traffic._bodies = run.bodies()
    assert traffic.line_walking.must_wait_to_cross(head, traffic._bodies)
    out.npc.place(ROOM, WAYS.gap_for(stall.stall_id).level_with(stall.interaction_point))
    assert not traffic.line_walking.must_wait_to_cross(head, traffic._bodies)


# --- Its NPCs -----------------------------------------------------------------------------


def test_npc_classes_know_how_fast_people_really_walk() -> None:
    low, high = NPC.walk_speed_range(SPEED_SCALE)
    assert (low, high) == pytest.approx((120.0, 160.0))
    assert MaleNormalStudent.walk_speed_range(1.0) == NPC.WALK_SPEED_M_S


def test_v5_npcs_have_persons_bodies_and_real_speeds_sped_up() -> None:
    run = _Run(7, populate=False)
    using = [run.traffic.place_in_stall(run.stall(index), 300) for index in range(3)]
    for trip in using:
        # At the toilet, facing the door (the stalls are on the top wall).
        assert trip.npc.rect.size == BODIES["male"]
    for _ in range(30 * 60):
        run.step()
    trips = run.traffic.trips
    assert len(trips) > len(using)
    for trip in trips:
        assert trip.npc.body == BODIES[trip.npc.gender]
        assert 120 <= trip.npc.walk_speed <= 160


def _frames(seed: int, offset, seconds: float):
    run = _Run(seed, offset)
    dx, dy = offset
    frames = []
    for _ in range(round(seconds * 60)):
        run.step()
        frame = []
        for trip in run.traffic.trips:
            x, y = _here(trip)
            if trip.npc.location == ROOM:
                x, y = x - dx, y - dy
            queue = trip.queue
            frame.append(
                (
                    trip.npc.name,
                    trip.npc.location,
                    trip.phase,
                    None if trip.stall is None else trip.stall.stall_id,
                    None if queue is None else queue.position_of(trip.npc),
                    (x, y),
                )
            )
        frames.append(frame)
    return frames


@pytest.mark.parametrize("seed", [1, 2])
def test_v5_moved_anywhere_runs_its_npcs_the_same(seed) -> None:
    here, moved = _frames(seed, (0, 0), 90), _frames(seed, OFFSET, 90)
    assert len(here) == len(moved)
    for number, (a, b) in enumerate(zip(here, moved)):
        assert len(a) == len(b), number
        for one, other in zip(a, b):
            assert one[:5] == other[:5], number
            assert abs(one[5][0] - other[5][0]) <= TOLERANCE, (number, one, other)
            assert abs(one[5][1] - other[5][1]) <= TOLERANCE, (number, one, other)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_v5_npcs_never_hold_each_other_up_for_long(seed) -> None:
    """With nobody else in the way (no player), no NPC is held up by another
    for 5 s; people come and go, and lock the stalls they use."""
    run = _Run(seed)
    held: dict[str, float] = defaultdict(float)
    longest = 0.0
    locked = set()
    gone = 0
    known = {trip.npc.npc_id for trip in run.traffic.trips}
    for _ in range(150 * 60):
        run.step()
        for trip in run.traffic.trips:
            walker = trip.walker
            if walker.blocked_by is not None and walker.blocked_by is not PLAYER:
                held[trip.npc.npc_id] = walker.blocked_s
                longest = max(longest, walker.blocked_s)
        for stall in run.stalls.stalls.values():
            if stall.lock_state.name == "LOCKED" and stall.occupant is not None:
                locked.add(id(stall.occupant))
        ids = {trip.npc.npc_id for trip in run.traffic.trips}
        gone += len(known - ids)
        known = ids
    assert longest < 5.0
    assert gone >= 5
    assert len(locked) >= 5


# --- RF-3a: from V0's test_restroom_lane -------------------------------------------


def test_head_of_the_line_waits_for_the_player_to_leave_the_door() -> None:
    """07B-3a.1: the player (just out of the stall, say) stands at its door:
    the head of its line waits in its place, asks them once, and goes in
    once they have moved."""
    run = _Run(2, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    stall = run.stall(1)
    (head,) = traffic.place_in_line(stall, 1)
    spot = head.queue.spot(0)
    run.player = pygame.Rect(0, 0, 25, 13)
    run.player.center = stall.interaction_point

    for _ in range(120):
        run.step()

    assert head.phase is TripPhase.QUEUED
    assert head.npc.position.distance_to(spot) < 1
    assert traffic.take_player_notices() == [head.npc.EXCUSE_LINE]
    run.player = None
    assert _until(run, lambda: head.phase is TripPhase.USING, 10)
    assert stall.occupant is head.npc


# --- B8: a moment at a door it pushed; locking again -----------------------------------------


def _every_stall_taken(locked: bool):
    """Every stall taken, its door shut, (not) locked; an NPC sent in."""
    run = _Run(3, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    for index in range(3):
        trip = traffic.place_in_stall(run.stall(index), 300)
        trip.lock_pending = False
        if locked:
            run.stall(index).lock_door()
        else:
            run.stall(index).unlock_door()
    for _ in range(60):
        run.step()
    return run, traffic.send_in()


@pytest.mark.parametrize("locked", [False, True])
def test_an_npc_stands_a_moment_at_a_door_it_pushed_before_it_goes_on(locked) -> None:
    """B8 (the user): about 1 s at one that swung open on someone, about
    0.5 s at one that did not give."""
    from restroom_traffic import door_pause

    run, trip = _every_stall_taken(locked)
    assert _until(run, lambda: trip.paused_at is not None, 20)
    stall, at = trip.stall, _here(trip)
    tried = "locked" if locked else "opened"
    if not locked:
        assert stall.occupant.door_pushed_open  # (it swung open on them)
    frames = 0
    while trip.paused_at is not None:
        run.step()
        frames += 1
        assert _here(trip) == at and frames < 120
    low, high = (0.4, 0.6) if locked else (0.8, 1.2)  # (each its own, about 0.5 s and 1 s)
    assert low * 60 - 1 <= frames <= high * 60 + 1
    assert frames == pytest.approx(door_pause(trip.npc, stall, tried) * 60, abs=1)
    assert trip.stall is not stall or trip.queue is not None  # (then on: another door, or a line)


def test_an_empty_stall_it_goes_into_without_standing_at_its_door() -> None:
    run = _Run(3, populate=False)
    run.traffic.stop_arrivals()
    trip = run.traffic.send_in()
    paused = []
    assert _until(run, lambda: trip.phase is TripPhase.USING, 20, lambda: paused.append(trip.paused_at))
    assert not any(paused)


def test_one_that_had_not_locked_locks_its_door_2_s_after_it_was_pushed_open_and_shut() -> None:
    """B8 (the user)."""
    from restroom_traffic import RELOCK_AFTER_S
    from stall import DoorState, LockState

    run = _Run(3, populate=False)
    traffic = run.traffic
    traffic.stop_arrivals()
    pushed, left = run.stall(0), run.stall(1)
    for stall in (pushed, left):
        traffic.place_in_stall(stall, 300).lock_pending = False
        stall.unlock_door()
    for _ in range(30):
        run.step()
    pushed.push_door()
    assert pushed.door_state is not DoorState.CLOSED
    assert _until(run, lambda: pushed.door_state is DoorState.CLOSED, 10)
    shut = 0
    while pushed.lock_state is not LockState.LOCKED:
        run.step()
        shut += 1
        assert shut < 300
    assert shut == pytest.approx(RELOCK_AFTER_S * 60, abs=2)
    assert left.lock_state is LockState.UNLOCKED  # (nobody pushed theirs)
