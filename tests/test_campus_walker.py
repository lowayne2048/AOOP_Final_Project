"""M5-3c (the user): out on the campus nobody works out a way round anyone;
they run into each other. On a route one stops a moment, steps a little
aside and walks on along it (behind someone walking the same way it keeps
behind them); walking about it turns a random way; held up long enough it
walks through other NPCs, never through the player."""

import os
from random import Random

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

import pygame  # noqa: E402

from campus_walker import PAUSE_S, THROUGH_AFTER_S, CampusWalker  # noqa: E402
from layout_prototypes import BODIES  # noqa: E402
from map_data import campus_id  # noqa: E402
from npc import MaleNormalStudent  # noqa: E402

FRAME = 1 / 60


def _person(number: int, x: float, y: float) -> MaleNormalStudent:
    npc = MaleNormalStudent(f"c-{number}", "n", walk_speed=60.0)
    npc.set_body(BODIES["male"])
    npc.place(campus_id(), (x, y))
    return npc


def _world(*people, player: pygame.Rect | None = None, walls=()):
    walls = [pygame.Rect(wall) for wall in walls]

    def blocked(rect):
        return rect.collidelist(walls) != -1

    def in_the_way(mover, rect, previous):
        if player is not None and rect.colliderect(player) and not previous.colliderect(player):
            return "player"
        for other in people:
            if other is not mover and rect.colliderect(other.rect) and not previous.colliderect(other.rect):
                return other
        return None

    return blocked, in_the_way


def _walk(walker: CampusWalker, seconds: float) -> bool:
    done = False
    for _ in range(round(seconds / FRAME)):
        done = walker.walk(FRAME) or done
    return done


def test_it_walks_its_route_to_the_end() -> None:
    npc = _person(1, 0, 0)
    blocked, in_the_way = _world(npc)
    walker = CampusWalker(npc, Random(1), blocked, in_the_way)
    walker.follow([(100.0, 0.0), (100.0, 100.0)])
    assert _walk(walker, 4.0) and npc.position == pygame.Vector2(100, 100) and walker.bumps == 0


def test_run_into_someone_standing_it_stops_steps_aside_and_walks_on() -> None:
    npc, other = _person(1, 0, 0), _person(2, 60, 0)
    blocked, in_the_way = _world(npc, other)
    walker = CampusWalker(npc, Random(2), blocked, in_the_way)
    walker.follow([(200.0, 0.0)])
    stopped_at = None
    for _ in range(round(1.0 / FRAME)):
        walker.walk(FRAME)
        if walker.bumps and stopped_at is None:
            stopped_at = pygame.Vector2(npc.position)
            assert PAUSE_S[0] - FRAME <= walker.pause_s <= PAUSE_S[1]
            assert walker._aside is not None and walker.waypoints[0] == walker._aside
    assert stopped_at is not None and npc.position.x < 60
    assert _walk(walker, 6.0) and npc.position == pygame.Vector2(200, 0)
    assert walker.passed_through == 0


def test_behind_someone_walking_the_same_way_it_keeps_behind_them() -> None:
    npc, ahead = _person(1, 0, 0), _person(2, 30, 0)
    blocked, in_the_way = _world(npc, ahead)
    walker = CampusWalker(npc, Random(3), blocked, in_the_way, velocity_of=lambda who: pygame.Vector2(30, 0))
    walker.follow([(300.0, 0.0)])
    followed = 0
    for _ in range(round(2.0 / FRAME)):
        walker.walk(FRAME)
        followed += walker.following
        ahead.position.x += 30 * FRAME
    assert walker.bumps == 0 and followed > 30 and npc.position.x < ahead.position.x


def test_held_up_long_enough_it_walks_through_others_but_never_the_player() -> None:
    npc, wall_of_people = _person(1, 0, 0), [_person(n, 40, y) for n, y in enumerate(range(-200, 201, 20), 2)]
    blocked, in_the_way = _world(npc, *wall_of_people, walls=[(-30, -230, 10, 460), (-30, -230, 200, 10), (-30, 220, 200, 10)])
    walker = CampusWalker(npc, Random(4), blocked, in_the_way)
    walker.follow([(120.0, 0.0)])
    _walk(walker, THROUGH_AFTER_S - 1.0)
    assert walker.passed_through == 0 and npc.position.x < 40
    assert _walk(walker, 6.0) and walker.passed_through == 1
    # The player is never walked through.
    npc2 = _person(50, 0, 300)
    player = pygame.Rect(30, 285, 30, 30)
    blocked, in_the_way = _world(npc2, player=player)
    walker = CampusWalker(npc2, Random(5), blocked, in_the_way)
    walker.follow([(120.0, 300.0)])
    _walk(walker, THROUGH_AFTER_S + 3.0)
    assert not npc2.rect.colliderect(player)


def test_walking_about_it_stays_in_its_area_and_turns_a_random_way_when_it_runs_into_someone() -> None:
    npc, other = _person(1, 50, 50), _person(2, 150, 150)
    blocked, in_the_way = _world(npc, other)
    walker = CampusWalker(npc, Random(6), blocked, in_the_way)
    area = pygame.Rect(0, 0, 200, 200)
    walker.wander(area)
    for _ in range(round(60.0 / FRAME)):
        assert not walker.walk(FRAME)
        assert area.inflate(1, 1).collidepoint(npc.position)
    assert walker.passed_through == 0
    # Running into someone: a new leg straight away (no stop).
    walker.pause_s, walker.waypoints = 0.0, [(150.0, 150.0)]
    npc.position.update(110, 110)
    for _ in range(180):
        walker.walk(FRAME)
        if walker.bumps:
            break
    assert walker.bumps and walker.pause_s == 0 and walker.waypoints != [(150.0, 150.0)]
