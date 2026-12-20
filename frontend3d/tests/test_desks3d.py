"""M4-4: the pupils at their desks as they are seen (desks3d)."""

import math
import os

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")

import pytest  # noqa: E402
from panda3d.core import NodePath  # noqa: E402

from classmates import GET_UP_S  # noqa: E402
from floor_plan import DESK  # noqa: E402
from frontend3d import desks3d  # noqa: E402
from frontend3d.desks3d import CHAIR_M, DESK_M, DOING, desk_pose, place  # noqa: E402
from frontend3d.figure3d import Figure  # noqa: E402
from frontend3d.game3d import Frontend, new_game  # noqa: E402
from frontend3d.looks3d import HEIGHTS, Look, look_of  # noqa: E402
from frontend3d.motion3d import Motion, strike  # noqa: E402
from frontend3d.tests.test_motion3d import _points  # noqa: E402
from frontend3d.world3d import PX_PER_M, floor_height  # noqa: E402
from map_data import HOME_FLOOR  # noqa: E402
from tests.test_classmates import _set_off  # noqa: E402

DT = 1 / 60
BODIES = {"male": (0.50, 0.26), "female": (0.40, 0.28)}


def _frontend():
    frontend = Frontend(new_game(7, "male"), NodePath("render"), NodePath("camera"))
    frontend.view.sight = lambda scene: lambda point, floor, up=0.0: True
    for traffic in frontend.manager.school.traffic.values():
        traffic.stop_arrivals()
    return frontend


@pytest.mark.parametrize("gender", ["male", "female"])
def test_the_hands_are_on_the_desk_not_in_it_and_the_knees_under_it(gender) -> None:
    edge = (12 + 2 + 2) / PX_PER_M  # the desk's near side before the hips: CHAIR, CHAIR_GAP
    for height in HEIGHTS[gender][2:]:
        figure, motion = Figure(Look(gender, height, "bob" if gender == "female" else "short_boy"), *BODIES[gender]), Motion(gender, "a")
        motion.size = figure.lift
        for doing in (*DOING, "chat"):
            strike(figure, desk_pose(motion, doing, 1))
            knees = max(figure.joints[f"shin_{side}"].getTightBounds(figure.node)[1].z for side in ("left", "right"))
            assert knees < DESK_M - 0.16 + 0.03, doing  # the tray's underside
            for side in ("left", "right"):
                arm = _points(figure.joints[f"forearm_{side}"].getChild(0), figure.node)
                if doing == "chat":
                    assert min(p.z for p in arm) > CHAIR_M + 0.05 and max(p.y for p in arm) < edge + 0.12
                    continue
                over = [p.z for p in arm if p.y > edge + 0.02]
                assert over and DESK_M - 0.012 < min(over) < DESK_M + (0.20 if doing == "phone" else 0.05), (doing, height)
            face = figure.joints["head"].getTightBounds(figure.node)[0].z
            assert face > DESK_M - 0.02, doing


def _on_their_way(manager) -> set:
    """M5-2a: the pupils walking about (whose figures the desks keep)."""
    return {trip.npc.looks_like for traffic in manager.school.traffic.values() for trip in traffic.trips}


def test_the_whole_class_sits_at_its_desks_in_two_pieces_each() -> None:
    frontend = _frontend()
    ways, desks = frontend.manager.school.floor_ways[HOME_FLOOR], frontend.view.desks
    assert set(ways.seated.values()) <= set(desks.sitters) <= set(ways.seated.values()) | _on_their_way(frontend.manager)
    frontend.step(DT)
    chats = {}
    for seat, npc in ways.seated.items():
        sitter = desks.sitters[npc]
        assert sitter.still is not None and not sitter.node.isHidden()
        parts = sitter.node.findAllMatches("**/+GeomNode")
        assert sum(part.node().getNumGeoms() for part in parts) <= 3  # the phone, a third
        at = sitter.node.getPos()
        assert abs(at.x * PX_PER_M - seat.chair[0]) < 3 and abs(-at.y * PX_PER_M - seat.chair[1]) < 1
        assert at.z == pytest.approx(floor_height(HOME_FLOOR) / PX_PER_M)
        assert sitter.node.getH() == pytest.approx(-90)  # the blackboard: east
        low, high = sitter.node.getTightBounds()
        assert (high.y - low.y) * PX_PER_M < 2 * DESK[1]
        if sitter.doing[0] == "chat":
            chats[seat.index] = sitter.doing[1]
    assert chats and all(chats.get(index + side) == -side for index, side in chats.items())  # with each other


def test_up_and_down_without_a_jump_as_the_same_one() -> None:
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    ways, traffic = manager.school.floor_ways[HOME_FLOOR], manager.school.traffic["mens"]
    traffic._bodies = manager.bodies()
    trip = _set_off(traffic, ways)
    seat, npc = traffic.outside.seat_of(trip), trip.npc
    mate = npc.looks_like
    figure = view.desks.sitters[mate].figure
    assert look_of(npc) == look_of(mate) == figure.look

    def head():
        return figure.joints["head"].getPos(view.render)

    frontend.step(DT)
    assert view.desks.sitters[mate].node.isHidden() and view.npcs[npc.npc_id].isAncestorOf(figure.node)
    heads = [head()]
    low = heads[0].z
    for _ in range(round(GET_UP_S / DT) + 30):
        frontend.step(DT)
        heads.append(head())
    assert max((a - b).length() for a, b in zip(heads, heads[1:])) < 0.07
    assert heads[-1].z - low > 0.30
    # Back: down on it again, then still.
    traffic._trips.remove(trip)
    npc.location = None
    npc.position.update(seat.spot)
    ways.sit_down(seat, npc)
    heads = []
    for _ in range(round((GET_UP_S + desks3d.AROUND_S) / DT) + 3):
        frontend.step(DT)
        if view.desks.sitters[mate].still is None:
            heads.append(head())
    assert len(heads) > 80 and max((a - b).length() for a, b in zip(heads, heads[1:])) < 0.07
    assert heads[0].z - heads[-1].z > 0.30
    assert view.desks.sitters[mate].still is not None and npc.npc_id not in view.npcs
    assert view.desks.sitters[mate].node.getNumChildren() == 1  # not the one of before too
    assert view.desks.sitters[mate].figure is figure


def test_whoever_is_gone_from_another_class_and_the_last_game_are_let_go() -> None:
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    ways = manager.school.floor_ways[HOME_FLOOR]
    number = next(number for number in ways.classrooms if number != ways.home)
    # (B4: one not going out this break: one yet to set off is kept, rightly.)
    going = {outing.seat for outing in manager.school.outings.outings} if manager.school.outings else set()
    seat = next(seat for seat in ways.classrooms[number].seats if seat not in going)
    trip = manager.school.traffic["mens"].new_trip()
    manager.school.traffic["mens"]._trips.remove(trip)
    # (M5-2a: as the pupil of that seat, who went out.)
    pupil = trip.npc.looks_like = ways.rosters[number].go(seat)
    ways.sees = lambda point: True
    ways.sit_down(seat, trip.npc)
    frontend.step(DT)
    assert pupil in view.desks.sitters
    ways.sees = lambda point: False
    frontend.step(DT)
    assert pupil not in view.desks.sitters
    old = set(view.desks.sitters)
    manager.start_game("male")
    frontend.step(DT)
    seated = set(manager.school.floor_ways[HOME_FLOOR].seated.values())
    assert seated <= set(view.desks.sitters) <= seated | _on_their_way(manager) and not old & set(view.desks.sitters)
    assert view.desks.root.getNumChildren() == len(view.desks.sitters)


def test_beside_the_chair_at_the_end_and_over_it_at_the_start() -> None:
    frontend = _frontend()
    ways = frontend.manager.school.floor_ways[HOME_FLOOR]
    seat = next(iter(ways.seated))
    figure, motion, node = Figure(Look("female", 1.58, "bob"), *BODIES["female"]), Motion("female", "a"), NodePath("node")
    figure.node.reparentTo(node)
    pose = desk_pose(motion, "write")
    for since, (x, y), yaw in ((0.0, seat.chair, 0.0), (GET_UP_S, seat.spot, 90.0)):
        assert place(node, figure, motion, seat, HOME_FLOOR, since, pose) == pytest.approx(yaw)
        assert math.dist((node.getX() * PX_PER_M, -node.getY() * PX_PER_M), (x, y)) < 2.1


def test_the_next_break_keeps_the_building_and_whoever_sits() -> None:
    # M5-3b: the same building again (no seconds spent building it), the
    # same pupils sitting down at once, only the stall doors new.
    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    frontend.step(DT)
    building, sitters = view.scene, dict(view.desks.sitters)
    doors = {key: door.stall for key, door in view.scene.doors.items()}
    seated = {npc for ways in manager.school.floor_ways.values() for npc in ways.seated.values()}
    assert seated
    manager._next_break()
    frontend.step(DT)
    assert view.scene is building and view.built_for is manager.current_scene
    again = {npc for ways in manager.school.floor_ways.values() for npc in ways.seated.values()}
    assert again == seated
    assert all(view.desks.sitters.get(npc) is sitters[npc] for npc in seated)
    assert view.scene.doors.keys() == doors.keys()
    assert all(view.scene.doors[key].stall is not stall for key, stall in doors.items())
    assert len(building.root.findAllMatches("doors")) == 1


def test_a_pupil_is_made_once_a_game_and_a_step_at_a_time_while_walking() -> None:
    # M5-4e: back at the desk after being let go, the same figure, not made
    # again; one never made before is made a little a frame, not whole.
    # M5-4f: kept for the game only for the player's class.
    from types import SimpleNamespace

    frontend = _frontend()
    manager, view = frontend.manager, frontend.view
    ways, desks = manager.school.floor_ways[HOME_FLOOR], frontend.view.desks
    pupil = next(npc for seat, npc in ways.seated.items() if seat.class_number == ways.home)
    number = next(number for number in ways.classrooms if number != ways.home)
    stranger = manager.school.traffic["mens"].new_trip().npc
    manager.school.traffic["mens"]._trips.pop()
    stranger.looks_like = ways.rosters[number].go(ways.classrooms[number].seats[0])
    made = view._figure(stranger)
    assert made.node is None and made is desks.figure(stranger.looks_like)
    figure = desks.sitters[pupil].figure
    nobody = {HOME_FLOOR: SimpleNamespace(seated={}, home=ways.home, rosters=ways.rosters)}
    desks.sync(nobody, DT, lambda point, floor: True, {}.get, {stranger.looks_like})  # up and gone
    assert pupil not in desks.sitters and figure.node.getParent().isEmpty()
    assert desks.sitter(pupil).figure is figure
    assert stranger.looks_like in desks.made
    desks.sync(nobody, DT, lambda point, floor: True, {}.get, set())  # back in its class, unseen
    assert stranger.looks_like not in desks.made

def test_who_is_to_set_off_is_made_before_they_do(monkeypatch) -> None:
    # M5-4f: those yet to set off are made ahead, the first first.
    from frontend3d import view3d

    frontend = _frontend()
    view, outings, desks = frontend.view, frontend.manager.school.outings, frontend.view.desks
    scene = view.game_scene()
    waiting = sorted((o for o in outings.outings if o.walker is None), key=lambda outing: outing.set_off_s)
    assert [pupil for pupil, _ in zip(view._pupils(), waiting)] == [outing.pupil for outing in waiting]
    first = next(outing for outing in waiting if outing.pupil not in desks.made)
    monkeypatch.setattr(outings, "npcs", lambda: [])  # (nobody out yet, before them)
    monkeypatch.setattr(outings, "others_out", lambda: [])
    monkeypatch.setattr(view3d, "MAKING_S", 5.0)
    view._make_ahead(scene)
    assert desks.made[first.pupil].node is not None

def test_a_stranger_gone_in_leaves_its_figure_to_the_next_of_its_gender() -> None:
    # M5-4f: the other buildings' pupils share figures.
    frontend = _frontend()
    view, others = frontend.view, [other.npc for other in frontend.manager.school.outings.others]
    one = others[0]
    same = next(npc for npc in others[1:] if npc.gender == one.gender)
    other = next(npc for npc in others if npc.gender != one.gender)
    figure = view._figure(one, True)
    figure.finish()
    view._forget_the_gone({})
    assert view._figure(other, True) is not figure
    assert view._figure(same, True) is figure


def test_what_there_is_after_a_games_first_frame_is_left_out_of_the_collectors_rounds() -> None:
    # M5-4f: gc.freeze, so that a full collection does not take ~30 ms.
    import gc

    frontend = _frontend()
    gc.unfreeze()
    frontend.manager.start_game("male")
    frontend.step(DT)
    try:
        assert gc.get_freeze_count() > 10_000  # (a few hundred may be anyway)
    finally:
        gc.unfreeze()
