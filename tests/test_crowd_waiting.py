"""M5-3c (the user): in a crowd one waits where one stands till the way is
clear, then sets off after a moment of one's own; given up after
CROWD_GIVE_UP_S, one goes through. A* is looked for at most
SEARCHES_PER_FRAME times a frame in the whole game; Bodies finds those
near by squares (the same as looking through everyone); M5-3d: those
walking together are never in each other's way."""

import os
from random import Random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

import npc_walker  # noqa: E402
from collision import Bodies  # noqa: E402
from layout_prototypes import BODIES  # noqa: E402
from map_data import hallway_id  # noqa: E402
from npc import MaleNormalStudent  # noqa: E402
from npc_walker import CROWD_GIVE_UP_S, CROWD_REACTION_S, NPCWalker, PASS_THROUGH_AFTER_S  # noqa: E402
from routing_walker import SEARCHES_PER_FRAME, SearchBudget  # noqa: E402

FRAME = 1 / 60
HALL = hallway_id(2)


def _person(number: int, x: float, y: float = 550.0) -> MaleNormalStudent:
    npc = MaleNormalStudent(f"t-{number}", "n", walk_speed=60.0)
    npc.set_body(BODIES["male"])
    npc.place(HALL, (x, y))
    npc.face((1, 0))
    return npc


class _Still:
    """Someone standing in the crowd (held up, as walkers say), on its way
    east (M5-3g: one waits only behind those going its way)."""

    def __init__(self, held: bool = True, to: tuple[float, float] = (900.0, 550.0)) -> None:
        self.velocity = pygame.Vector2()
        self.blocked_s = 1.0 if held else 0.0
        self.blocked_by = None
        self.since_player_s = float("inf")
        self.still_s = 5.0
        self.crowd_wait_s = 0.0
        self.waypoints = [to]
        self.homeward = False


def _crowd(walking_on: bool = False):
    """One walking east into three standing just ahead of it."""
    walker_npc = _person(0, 100)
    ahead = [_person(1, 128), _person(2, 160), _person(3, 190)]
    walker = NPCWalker(walker_npc)
    walker.waypoints = [(400.0, 550.0)]
    walker.blocked_s = 0.1  # (just held up: it looks)
    others = {npc: _Still() for npc in ahead}
    if walking_on:
        for still in others.values():
            still.velocity = pygame.Vector2(60, 0)
            still.blocked_s = 0.0
    walkers = {walker_npc: walker, **others}
    bodies = Bodies([walker_npc, *ahead], walker_of=walkers.get)
    return walker, ahead, bodies, others


def test_a_crowd_across_its_way_it_does_not_wait_for() -> None:
    """M5-3g (the user: two held up, soon a whole jam): those standing in
    front going across its way (or with nowhere to go) are no crowd to wait
    behind: round them as before."""
    for to in ((128.0, 100.0), None):
        walker, _, bodies, others = _crowd()
        for still in others.values():
            still.waypoints = [] if to is None else [to]
        for _ in range(round(1.0 / FRAME)):
            walker.walk(FRAME, bodies)
        assert walker.crowd_waits == 0 and walker.crowd_wait_s == 0


def test_in_a_crowd_that_stands_it_waits_where_it_is_and_looks_for_no_way_round() -> None:
    walker, _, bodies, _ = _crowd()
    start = pygame.Vector2(walker.npc.position)
    for _ in range(round(2.0 / FRAME)):
        walker.walk(FRAME, bodies)
    assert walker.crowd_wait_s > 1.9 and walker.crowd_waits == 1
    assert walker.npc.position == start and not walker.detour and not walker.passing_through


def test_with_crowd_waiting_off_it_steps_about_instead(monkeypatch) -> None:
    monkeypatch.setattr(npc_walker, "CROWD_WAITING", False)
    walker, _, bodies, _ = _crowd()
    for _ in range(round(2.0 / FRAME)):
        walker.walk(FRAME, bodies)
    assert walker.crowd_wait_s == 0 and walker.crowd_waits == 0


def test_behind_people_walking_on_it_does_not_wait() -> None:
    walker, _, bodies, _ = _crowd(walking_on=True)
    for _ in range(10):
        walker.walk(FRAME, bodies)
    assert walker.crowd_waits == 0


def test_once_the_way_is_clear_it_sets_off_after_a_moment_of_its_own() -> None:
    walker, ahead, bodies, _ = _crowd()
    for _ in range(round(1.0 / FRAME)):
        walker.walk(FRAME, bodies)
    assert walker.crowd_wait_s > 0
    for npc in ahead:
        npc.position.y += 300  # gone from in front
    start = pygame.Vector2(walker.npc.position)
    low, high = CROWD_REACTION_S
    waited = 0.0
    while walker.npc.position == start and waited < 2.0:
        walker.walk(FRAME, bodies)
        waited += FRAME
    assert low - FRAME <= waited <= high + 2 * FRAME
    assert walker._reaction_s == Random(f"react {walker.npc.npc_id}").uniform(*CROWD_REACTION_S)
    assert walker.crowd_wait_s == 0


def test_after_waiting_long_enough_it_goes_through() -> None:
    walker, _, bodies, _ = _crowd()
    for _ in range(round((CROWD_GIVE_UP_S - 0.5) / FRAME)):
        walker.walk(FRAME, bodies)
    assert walker.crowd_wait_s > 0 and walker.stuck_s < PASS_THROUGH_AFTER_S
    for _ in range(round(1.0 / FRAME)):
        walker.walk(FRAME, bodies)
    assert walker.crowd_wait_s == 0 and walker.stuck_s >= PASS_THROUGH_AFTER_S


def test_face_to_face_the_one_on_its_way_back_gives_way() -> None:
    out, back = _person(1, 100), _person(2, 130)
    out_walker, back_walker = NPCWalker(out), NPCWalker(back)
    out_walker.blocked_by, back_walker.blocked_by = back, out
    back_walker.homeward = True
    walkers = {out: out_walker, back: back_walker}
    bodies = Bodies([out, back], walker_of=walkers.get)
    assert back_walker._gives_way_to(out, bodies) and not out_walker._gives_way_to(back, bodies)
    back_walker.homeward = False  # both out: the smaller id
    assert out_walker._gives_way_to(back, bodies) and not back_walker._gives_way_to(out, bodies)


def test_a_frame_has_only_so_many_searches_for_a_way() -> None:
    budget = SearchBudget()
    assert [budget.take() for _ in range(SEARCHES_PER_FRAME + 2)] == [True] * SEARCHES_PER_FRAME + [False] * 2
    assert budget.refused == 2
    budget.new_frame()
    assert budget.take()


def test_those_near_are_found_by_squares_as_by_looking_through_everyone(monkeypatch) -> None:
    import collision

    chance = Random(5)
    people = [_person(n, chance.uniform(0, 2000), chance.uniform(400, 700)) for n in range(120)]
    for npc in people[::7]:
        npc.place(hallway_id(1), (npc.position.x, npc.position.y))  # (another floor: same coordinates)
    headings = [pygame.Vector2(1, 0).rotate(chance.uniform(0, 360)) for _ in people]

    def look():
        bodies = Bodies(people, indexed=True)
        return [
            (bodies.ahead(npc, way, 72), bodies.count_ahead(npc, way, 100, 40),
             bodies.path_clear(npc, [npc.position, npc.position + way * 120]))
            for npc, way in zip(people, headings)
        ]

    quick = look()
    monkeypatch.setattr(collision, "_CELL", 10**9)  # one square: everyone
    assert look() == quick and sum(found[0] is not None for found in quick) > 10


def test_one_put_elsewhere_in_the_same_place_is_looked_up_there() -> None:
    import npc as npc_module

    mover, far = _person(1, 100), _person(2, 1500)
    bodies = Bodies([mover, far], indexed=True)
    way = pygame.Vector2(1, 0)
    assert bodies.ahead(mover, way, 72) is None
    changes = npc_module.LOCATION_CHANGES
    far.place(far.location, (mover.position.x + 40, mover.position.y))
    assert npc_module.LOCATION_CHANGES == changes + 1
    assert bodies.ahead(mover, way, 72)[0] is far


def test_those_walking_together_are_not_in_each_others_way() -> None:
    leader, mate, stranger = _person(1, 100), _person(2, 118), _person(3, 300)
    rect = pygame.Rect(leader.rect).move(10, 0)
    together = frozenset([leader, mate])
    assert Bodies([leader, mate, stranger]).blocker(leader, rect, leader.rect) is mate
    bodies = Bodies([leader, mate, stranger], mates_of={leader: together, mate: together})
    assert bodies.blocker(leader, rect, leader.rect) is None
    assert bodies.ahead(leader, pygame.Vector2(1, 0), 60) is None
    stranger.position.x = 118 + 30
    assert bodies.ahead(leader, pygame.Vector2(1, 0), 120)[0] is stranger


def test_on_a_floor_the_player_is_not_on_one_held_up_walks_through_after_a_second() -> None:
    """M5-4b (the user): out of the player's sight on another floor nobody
    waits in a crowd or goes round: held up AWAY_THROUGH_S, through."""
    for player_at, through in ((hallway_id(1), True), (HALL, False)):
        walker, ahead, _, others = _crowd()
        walkers = {walker.npc: walker, **others}
        bodies = Bodies(
            [walker.npc, *ahead], player_location=player_at, player_rect=lambda: pygame.Rect(3000, 550, 20, 20),
            walker_of=walkers.get,
        )
        for _ in range(round((npc_walker.AWAY_THROUGH_S + 1.0) / FRAME)):  # (it walks up to them first)
            walker.walk(FRAME, bodies)
        assert (walker.pass_throughs > 0 and walker.npc.position.x > ahead[0].position.x) is through
        assert (walker.crowd_waits == 0) is through


def test_on_the_stairs_and_before_them_everyone_is_worked_out_in_full() -> None:
    """M5-4b: who goes on to the player's floor comes there apart."""
    walker, ahead, _, others = _crowd()
    walkers = {walker.npc: walker, **others}
    bodies = Bodies(
        [walker.npc, *ahead], player_location=hallway_id(1), player_rect=lambda: pygame.Rect(3000, 550, 20, 20),
        walker_of=walkers.get, near_stairs=[pygame.Rect(0, 400, 400, 300)],
    )
    assert not bodies.away_from_the_player(HALL, walker.npc.position)
    assert bodies.away_from_the_player(HALL, pygame.Vector2(1000, 550))
    for _ in range(round((npc_walker.AWAY_THROUGH_S + 1.0) / FRAME)):
        walker.walk(FRAME, bodies)
    assert walker.pass_throughs == 0 and walker.crowd_waits == 1
