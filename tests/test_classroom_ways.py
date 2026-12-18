"""M4-2: NPCs walk from their seats to the restrooms and back (classroom_ways,
player_sight, floor_walker, floor_journey: the restrooms' outside)."""

import math
from random import Random

import pygame
import pytest

from classroom_ways import FloorGround, FloorWays
from collision import Bodies
from floor_plan import CLASSROOM_DOOR, PLAYER_SEAT, COLUMNS, floor_plan
from floor_journey import DoorTurns
from layout_prototypes import BODIES
from map_data import FLOORS, HOME_FLOOR, hallway_id
from npc import MaleNormalStudent
from npc_trip import NPCTrip, TripPhase
from player_sight import sees
from scenes import SceneManager

FRAME = 1 / 60
PLANS = {floor: floor_plan(floor) for floor in FLOORS}


class _NoKeys:
    def __getitem__(self, key) -> bool:
        return False


def _game(seed: int = 7, going_out: bool = False) -> SceneManager:
    """M5-3c: nobody goes out of the building unless asked (the restrooms'
    traffic and the classes as they were; tests/test_outings.py has them)."""
    pygame.init()
    manager = SceneManager(
        npc_traffic=True, rng_seed=seed, floor_plan=floor_plan(HOME_FLOOR)
    )
    manager.urgency_frozen = True
    manager.first_person = True
    manager.going_out = going_out
    manager.start_game("male")
    return manager


def _stand(manager: SceneManager, point, yaw: float | None = None) -> None:
    player = manager.player
    player.position.update(point[0] - player.rect.width / 2, point[1] - player.rect.height / 2)
    if yaw is not None:
        player.yaw_deg = yaw


def _body(point, size) -> pygame.Rect:
    rect = pygame.Rect((0, 0), size)
    rect.center = (round(point[0]), round(point[1]))
    return rect


# --- What is in the way ---------------------------------------------------------------


@pytest.mark.parametrize("floor", FLOORS)
def test_the_ground_blocks_as_the_floors_whole_map_does(floor: int) -> None:
    data = PLANS[floor].map
    ground = FloorGround(PLANS[floor])
    things = [pygame.Rect(r) for r in (*data.walls, *data.partitions, *(f.rect for f in data.fixtures))]
    bounds = pygame.Rect(data.walkable_bounds)
    chance = Random(floor)
    shut = 0
    for _ in range(3000):
        rect = pygame.Rect(chance.randrange(-20, bounds.right), chance.randrange(-20, bounds.bottom), 25, 13)
        expected = not bounds.contains(rect) or rect.collidelist(things) != -1
        assert ground.blocks(rect) == expected, rect
        shut += expected
    assert 500 < shut < 2500


# --- The ways ----------------------------------------------------------------------------


@pytest.mark.parametrize("floor", FLOORS)
def test_every_seat_has_a_way_out_and_home_clear_of_everything(floor: int) -> None:
    """Step by step, with the bodies people have, lying as they walk."""
    plan = PLANS[floor]
    ways = FloorWays(plan)
    for room in ways.classrooms.values():
        assert len(room.seats) == 35
        assert PLAYER_SEAT[0] * COLUMNS + PLAYER_SEAT[1] not in {seat.index for seat in room.seats}
    for number, room in ways.classrooms.items():
        for seat in room.seats[:: 1 if number in (1, 6) else 4]:
            for restroom in plan.npc_restrooms:
                across, deep = BODIES["female" if restroom.room_id.startswith("w") else "male"]
                trips = (
                    (seat.spot, ways.way_out(seat.spot, restroom.outside_in, 10)),
                    (restroom.outside_out, ways.way_home(restroom.outside_out, seat, -10)),
                )
                assert trips[0][1][-1] == restroom.outside_in and trips[1][1][-1] == seat.spot
                for start, route in trips:
                    for a, b in zip([start, *route], route):
                        dx, dy = abs(b[0] - a[0]), abs(b[1] - a[1])
                        size = (deep, across) if dx > dy else (across, deep)
                        for step in range(0, int(max(dx, dy)) + 1, 5):
                            share = step / max(dx, dy, 1)
                            at = (a[0] + (b[0] - a[0]) * share, a[1] + (b[1] - a[1]) * share)
                            assert not ways.ground.blocks(_body(at, size)), (number, seat.index, a, b)


def test_someone_back_at_their_seat_leaves_the_aisle_free() -> None:
    ways = FloorWays(PLANS[HOME_FLOOR])
    room = ways.classrooms[3]
    at_seats = [_body(seat.spot, (25, 14)) for seat in room.seats]
    to = PLANS[HOME_FLOOR].npc_restrooms[0].outside_in
    for seat in room.seats:
        others = [rect for rect in at_seats if rect.center != _body(seat.spot, (25, 14)).center]
        assert ways.way_out(seat.spot, to, 0, others) == ways.way_out(seat.spot, to, 0)


def test_in_the_hallway_people_keep_to_their_right() -> None:
    ways = FloorWays(PLANS[HOME_FLOOR])
    west, east = (2000, ways.hallway_top + 40), (3000, ways.hallway_top + 40)
    going_west = ways.along_the_hallway(east, west, 0)[1][1]
    going_east = ways.along_the_hallway(west, east, 0)[1][1]
    # Facing west on the map, the right is up (the classrooms' side).
    assert going_west + 2 * 10 + 25 < going_east


def test_out_and_home_by_the_other_door_when_someone_stands_in_one() -> None:
    plan = PLANS[HOME_FLOOR]
    ways = FloorWays(plan)
    room = ways.classrooms[3]
    seat = room.seats[0]
    to, back = plan.npc_restrooms[0].outside_in, plan.npc_restrooms[0].outside_out

    def door(route) -> str:
        return next(ways.gates[point][0][1] for point in route if point in ways.gates)

    in_the_doorway = {
        side: _body((x, ways.hallway_top - 7), (25, 13)) for side, (x, _) in room.outside.items()
    }
    for find in (
        lambda people: ways.way_out(seat.spot, to, 0, people),
        lambda people: ways.way_home(back, seat, 0, people),
    ):
        first = door(find([]))
        other = "back" if first == "front" else "front"
        assert door(find([in_the_doorway[first]])) == other
        assert find(list(in_the_doorway.values())) is None


def test_round_by_another_aisle_when_someone_stands_in_it() -> None:
    ways = FloorWays(PLANS[HOME_FLOOR])
    room = ways.classrooms[3]
    seat = next(seat for seat in room.seats if seat.index == 2 * COLUMNS + 1)
    y = room.aisles[seat.aisle]
    front = room.node_point(("front", 1))
    in_front, behind = (seat.spot[0] + 60, y), (seat.spot[0] - 60, y)
    assert ways.way_home(front, seat, 0)[0] == (seat.spot[0], y)
    round_it = ways.way_home(front, seat, 0, [_body(in_front, (13, 25))])
    assert min(x for x, _ in round_it) < behind[0] and round_it[-1] == seat.spot
    assert ways.way_home(front, seat, 0, [_body(in_front, (13, 25)), _body(behind, (13, 25))]) is None


def test_off_the_ways_a_step_aside_leads_back_onto_them() -> None:
    """Round someone, beside the teacher's desk and in between two chairs:
    no straight way to anywhere (people stood there for good)."""
    ways = FloorWays(PLANS[1])
    for room_number, from_right, from_bottom, body in ((1, 61, 194.2, (25, 13)), (2, 0, 0, (20, 14))):
        room = ways.classrooms[room_number]
        left, top, width, depth = room.room
        here = (left + width - from_right, top + depth - from_bottom)
        if room_number == 2:
            chair = next(seat for seat in room.seats if seat.index == 2 * COLUMNS + 1)
            here = (chair.spot[0] - 6, chair.spot[1] + 1)
        to = PLANS[1].npc_restrooms[0].outside_in
        route = ways.way_out(here, to, 0, (), body)
        assert route is not None and route[-1] == to


# --- The doors ------------------------------------------------------------------------------


def test_a_door_is_walked_one_way_at_a_time() -> None:
    ways = FloorWays(PLANS[HOME_FLOOR])
    room = ways.classrooms[2]
    turns = DoorTurns(ways.gates)
    out = next(p for p, (gate, way) in room.gates.items() if gate[1] == "front" and way == "out")
    into = room.turn_in["front"]

    def trip(point, waypoint) -> NPCTrip:
        npc = MaleNormalStudent(f"n{point}", "n")
        npc.place(hallway_id(HOME_FLOOR), point)
        found = NPCTrip(npc, 2)
        found.waypoints = [waypoint]
        return found

    leaving, following = trip((out[0], out[1] - 10), out), trip((out[0], out[1] - 35), out)
    coming, far = trip((into[0] + 30, into[1]), into), trip((into[0] + 300, into[1]), into)
    assert turns.may_walk(leaving)
    assert not turns.may_walk(coming) and turns.may_walk(far)
    assert turns.may_walk(following)
    leaving.waypoints = [(0, 0)]
    assert not turns.may_walk(coming)
    following.npc.location = None
    assert turns.may_walk(coming)
    # By the other door nobody is in its way.
    assert turns.may_walk(trip(room.outside["back"], room.outside["back"]))


# --- What the player sees ----------------------------------------------------------------------


def test_the_player_sees_through_windows_and_doorways_not_through_walls() -> None:
    plan = PLANS[HOME_FLOOR]
    ways = FloorWays(plan)
    walls = plan.map.walls
    left, top, width, depth = plan.classrooms[2]
    inside = (left + width / 2, top + depth / 2)
    hallway_y = ways.hallway_top + 75
    window = next(f.rect for f in plan.map.fixtures if f.kind == "window_sill" and f.rect[1] > top and left < f.rect[0] < left + width)
    middle = window[0] + window[2] / 2
    at_window = (middle, top + depth - 60)
    assert sees((middle, hallway_y), -90, at_window, walls)
    assert not sees((middle, hallway_y), 90, at_window, walls)  # behind
    # Just past the edge of the view counts; well past it does not.
    assert sees((middle, hallway_y), -90 + 50, at_window, walls)
    assert not sees((middle, hallway_y), -90 + 75, at_window, walls)
    door_x = ways.classrooms[3].outside["front"][0]
    assert sees((door_x, hallway_y), -90, (door_x, top + depth - 100), walls)
    # From the next classroom, the wall between; from along the hallway.
    neighbour = plan.classrooms[3]
    assert not sees((neighbour[0] + neighbour[2] / 2, inside[1]), 0, inside, walls)
    assert not sees((left - 900, ways.hallway_top + 20), 0, inside, walls)


def test_the_player_sees_only_the_floor_they_are_on() -> None:
    manager = _game()
    x, y = manager.player.rect.center
    ahead = (x + 100, y)
    manager.player.yaw_deg = 0
    assert manager.player_sees(HOME_FLOOR, ahead)
    assert not manager.player_sees(1, ahead) and not manager.player_sees(3, ahead)


# --- Standing up and sitting down ----------------------------------------------------------------


def test_standing_up_where_the_player_does_not_look() -> None:
    """Its own class if its seat is not seen; another class's otherwise;
    nowhere if every seat is seen."""
    manager = _game()
    traffic = manager.school.traffic["mens"]
    floor = traffic.outside._floor
    traffic._bodies = manager.bodies()
    floor.sees = lambda point: False
    trip = traffic.new_trip()
    drawn = trip.class_number
    assert traffic.outside.set_off(trip)
    seat = traffic.outside.seat_of(trip)
    assert trip.class_number == seat.class_number == drawn and seat in floor.taken
    assert tuple(trip.npc.position) == seat.spot and trip.waypoints[-1] == traffic.ways.entry

    trip = traffic.new_trip()
    room = floor.classrooms[trip.class_number]
    drawn = trip.class_number
    floor.sees = lambda point: room.is_in(point)
    assert traffic.outside.set_off(trip)
    assert trip.class_number == traffic.outside.seat_of(trip).class_number != drawn

    # (M4-4: but for the player's classmates, who may be seen.)
    floor.sees, floor.home, floor.seated = (lambda point: True), None, {}
    trip = traffic.new_trip()
    assert not traffic.outside.set_off(trip) and trip.npc.location is None


def test_back_at_a_seat_of_another_class_it_sits_until_nobody_looks() -> None:
    manager = _game()
    for traffic in manager.school.traffic.values():
        traffic.stop_arrivals()
    traffic = manager.school.traffic["mens"]
    floor = traffic.outside._floor
    traffic._bodies = manager.bodies()
    trip = traffic.send_out_from(traffic.ways.out_lane.start)
    floor.sees = lambda point: False
    for _ in range(round(60 / FRAME)):
        manager.update(FRAME, _NoKeys())
        if trip.phase is TripPhase.TO_CLASSROOM:
            break
    seat = traffic.outside.seat_of(trip)
    assert seat.class_number != floor.home
    floor.sees = lambda point: True
    for _ in range(round(50 / FRAME)):
        last = tuple(trip.npc.position)
        manager.update(FRAME, _NoKeys())
    assert math.dist(last, seat.spot) < 4
    assert trip not in traffic.trips and trip.npc.location is None  # in nobody's way
    # (M5-2a: the pupil it walks as.)
    assert floor.seated[seat] is trip.npc.looks_like and seat in floor.taken and seat not in floor.free_seats(seat.class_number)
    floor.sees = lambda point: False
    manager.update(FRAME, _NoKeys())
    assert seat not in floor.seated and seat not in floor.taken


def test_the_player_in_a_doorway_sends_people_out_by_the_other_door() -> None:
    """Someone already on their way to that door turns back."""
    manager = _game()
    for traffic in manager.school.traffic.values():
        traffic.stop_arrivals()
    traffic = manager.school.traffic["mens"]
    floor = traffic.outside._floor
    floor.sees = lambda point: False
    traffic._bodies = manager.bodies()
    trip = traffic._set_off()
    room = floor.classrooms[trip.class_number]
    gate = next(floor.gates[p][0] for p in trip.waypoints if p in floor.gates)
    for _ in range(round(30 / FRAME)):
        manager.update(FRAME, _NoKeys())
        if trip.npc.position.y > room.outside[gate[1]][1] - 80:
            break
    _stand(manager, (room.outside[gate[1]][0], floor.hallway_top - 2))
    for _ in range(round(25 / FRAME)):
        manager.update(FRAME, _NoKeys())
        if not room.is_in(tuple(trip.npc.position)):
            break
    other = "back" if gate[1] == "front" else "front"
    assert abs(trip.npc.position.x - room.outside[other][0]) < CLASSROOM_DOOR
    assert trip.walker.reroutes >= 1


def _walker_in_the_hallway(manager: SceneManager, here, waypoints):
    traffic = manager.school.traffic["mens"]
    npc = traffic.new_trip().npc
    npc.place(hallway_id(HOME_FLOOR), here)
    walker = traffic.trip_of(npc).walker
    walker.other_route = lambda blocker: None
    walker.waypoints = list(waypoints)
    return npc, walker


def test_outside_the_restroom_nobody_steps_into_a_wall() -> None:
    manager = _game()
    ground = manager.school.traffic["mens"].outside._floor.ground
    room = manager.school.traffic["mens"].outside._floor.classrooms[3]
    here = (room.outside["back"][0] + 150, room.outside["back"][1])
    npc, walker = _walker_in_the_hallway(manager, here, [(here[0], room.aisles[2])])
    for _ in range(180):
        walker.walk(FRAME, manager.bodies())
        assert not ground.blocks(npc.rect)
    assert walker.wall_stops > 30


def test_a_route_that_first_leads_away_is_getting_on() -> None:
    """Out by the far door, say: not stuck (it would push through people)."""
    manager = _game()
    y = manager.school.traffic["mens"].outside._floor.hallway_top + 75
    npc, walker = _walker_in_the_hallway(manager, (2000, y), [(2600, y), (2600, y + 30), (1900, y + 30)])
    for _ in range(180):
        walker.walk(FRAME, manager.bodies())
        assert walker.stuck_s < 0.5
    assert npc.position.x > 2300


# --- A break --------------------------------------------------------------------------------------


def test_a_break_seen_from_the_hallway() -> None:
    """The player walks along the hallway looking about: nobody stands up or
    is gone in view, nobody is in a wall, everyone goes back to their own
    seat, and nobody stands about on their way."""
    manager = _game(4)
    last: dict = {}
    came = gone = 0
    for frame in range(round(120 / FRAME)):
        now = frame * FRAME
        _stand(manager, (2000 + 1500 * math.sin(now / 20), 560), (now * 40) % 360)
        manager.update(FRAME, _NoKeys())
        here = {}
        bodies = manager.bodies()
        for room_id, traffic in manager.school.traffic.items():
            floor = int(room_id[-2]) if room_id.endswith("F") else HOME_FLOOR
            for trip in traffic.trips:
                npc = trip.npc
                if npc.location is None:
                    continue
                seat = traffic.outside.seat_of(trip)
                here[npc] = (tuple(npc.position), floor, seat)
                if npc.location != room_id:
                    assert not bodies.blocked_by_map(npc.location, npc.rect), npc.npc_id
                    if trip.waypoints:
                        assert trip.walker.still_s < 5, npc.npc_id
                if frame and npc not in last:
                    came += 1
                    assert math.dist(npc.position, seat.spot) < 4
                    assert npc.looks_like is not None or not manager.player_sees(floor, seat.spot), npc.npc_id
        for npc in last.keys() - here.keys():
            gone += 1
            position, floor, seat = last[npc]
            assert math.dist(position, seat.spot) < 30
            if manager.player_sees(floor, position):  # M4-4: sitting there
                assert manager.school.floor_ways[floor].seated[seat] in (npc, npc.looks_like)
        last = here
    assert came > 50 and gone > 20


# --- Looking ahead (collision) ----------------------------------------------------------------------


def test_looking_ahead_leaves_nobody_out_by_distance(monkeypatch) -> None:
    import collision

    chance = Random(3)
    people = []
    for number in range(60):
        npc = MaleNormalStudent(str(number), "n")
        npc.set_body(BODIES["male"] if number % 3 else None)
        npc.place("here", (chance.uniform(0, 400), chance.uniform(0, 400)))
        npc.face((chance.uniform(-1, 1), chance.uniform(-1, 1)))
        people.append(npc)
    bodies = Bodies(people)
    headings = [pygame.Vector2(1, 0).rotate(chance.uniform(0, 360)) for _ in people]

    def look():
        return [bodies.ahead(npc, way, reach) for npc, way in zip(people, headings) for reach in (30, 72)]

    quick = look()
    monkeypatch.setattr(collision, "_WIDEST_APART", math.inf)
    assert quick == look() and sum(found is not None for found in quick) > 20
