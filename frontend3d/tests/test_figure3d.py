"""What the pupils look like (looks3d), their shapes (figure3d), and how the
view makes them (view3d)."""

import os
from collections import Counter
from random import Random
from types import SimpleNamespace

import pytest

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")

from panda3d.core import NodePath  # noqa: E402

from frontend3d import colors3d, looks3d  # noqa: E402
from frontend3d.figure3d import _STYLES, PARTS, Figure  # noqa: E402
from frontend3d.looks3d import HEIGHTS, STYLES, Look, look_of, random_look  # noqa: E402
from frontend3d.people3d import person_heading  # noqa: E402
from npc import FemaleNormalStudent, MaleDelinquentStudent, MaleLonerStudent, MaleNormalStudent  # noqa: E402
from restroom_outside import EntranceOnly  # noqa: E402

BODIES = {"male": (0.50, 0.26), "female": (0.40, 0.28)}  # map_data's, m
ALL = [(gender, style) for gender in STYLES for style in STYLES[gender]]
MANY = 3000


def _looks(gender="female", manner="normal", count=MANY) -> list[Look]:
    return [random_look(Random(f"test {index}"), gender, manner) for index in range(count)]


def _share(looks, says) -> float:
    return 100 * sum(1 for look in looks if says(look)) / len(looks)


# --- looks ------------------------------------------------------------------------


@pytest.mark.parametrize("gender", ["male", "female"])
def test_looks_come_in_the_shares_they_are_given(gender) -> None:
    looks = _looks(gender)
    shares_of = (("style", STYLES[gender]), ("build", looks3d.BUILDS), ("skin", looks3d.SKINS), ("hair", looks3d.HAIRS[gender]), ("fringe", looks3d.FRINGES), ("eye_color", looks3d.EYE_COLORS), ("socks", looks3d.SOCKS))
    for name, shares in shares_of:
        seen = Counter(getattr(look, name) for look in looks)
        assert set(seen) == set(shares)
        for kind, share in shares.items():
            assert 100 * seen[kind] / len(looks) == pytest.approx(share * 100 / sum(shares.values()), abs=3.5), (name, kind)
    mean, spread, least, most = HEIGHTS[gender]
    heights = [look.height for look in looks]
    assert sum(heights) / len(heights) == pytest.approx(mean, abs=0.005)
    assert least <= min(heights) and max(heights) <= most
    assert _share(looks, lambda look: abs(look.height - mean) <= spread) > 60  # most are near it
    assert _share(looks, lambda look: look.glasses) == pytest.approx(22, abs=3.5)
    assert _share(looks, lambda look: look.mask) == pytest.approx(7, abs=2.5)
    assert _share(looks, lambda look: look.watch) == pytest.approx(15, abs=3)
    assert _share(looks, lambda look: look.clip is not None) == pytest.approx(18 * 0.92 if gender == "female" else 0, abs=3)
    assert _share(looks, lambda look: look.tone != "plain") == pytest.approx(12, abs=4)


def test_a_personality_shows() -> None:
    normal, delinquent, loner = (_looks("male", manner) for manner in ("normal", "delinquent", "loner"))

    def dyed(look):
        return look.hair not in looks3d.NATURAL

    assert _share(delinquent, dyed) > 70 > 35 > _share(normal, dyed)
    assert _share(delinquent, lambda look: look.earrings) > 35 > 10 > _share(normal, lambda look: look.earrings)
    assert _share(delinquent, lambda look: look.untidy) > 80 > 10 > _share(normal, lambda look: look.untidy)
    assert _share(loner, lambda look: look.glasses) == pytest.approx(45, abs=3.5)
    assert _share(loner, lambda look: look.long_fringe) > 60
    assert min(look.brows for look in delinquent) > 0 > max(look.brows for look in loner)


def test_an_npc_always_looks_the_same_and_the_next_game_has_others() -> None:
    npc = MaleNormalStudent("mens-npc-3", "", walk_speed=131.25)
    assert look_of(npc) == look_of(MaleNormalStudent("mens-npc-3", "", walk_speed=131.25))
    others = {look_of(MaleNormalStudent("mens-npc-3", "", walk_speed=120 + index / 7)) for index in range(20)}
    assert len(others) == 20


def test_an_npcs_look_follows_its_gender_personality_and_floor() -> None:
    assert look_of(FemaleNormalStudent("womens-npc-1", "")).gender == "female"
    assert look_of(MaleNormalStudent("mens-npc-1", "")).gender == "male"
    grades = [look_of(MaleNormalStudent(f"{room}-npc-1", "")).grade for room in ("mens-1F", "mens", "mens-3F")]
    assert grades == [1, 2, 3] and look_of(MaleNormalStudent("debug-mens-locked", "")).grade == 2
    assert looks3d.manner_of(MaleDelinquentStudent("mens-npc-1", "")) == "delinquent"
    assert looks3d.manner_of(MaleLonerStudent("mens-npc-1", "")) == "loner"


# --- shapes -----------------------------------------------------------------------


def test_every_style_has_a_shape() -> None:
    assert {style for _, style in ALL} == set(_STYLES)


@pytest.mark.parametrize("gender, style", ALL)
def test_a_figure_is_as_tall_as_its_look_and_within_the_body_that_collides(gender, style) -> None:
    for height, build in ((HEIGHTS[gender][2], "slim"), (HEIGHTS[gender][3], "sturdy")):
        shoulders, depth = BODIES[gender]
        node = Figure(Look(gender, height, style, build=build, watch=True, glasses=True, tuft=True, bow=0, earrings=True), shoulders, depth).node
        low, high = node.getTightBounds()
        assert low.z == pytest.approx(0.0, abs=1e-4) and high.z == pytest.approx(height, abs=1e-4)
        assert -shoulders / 2 - 1e-4 <= low.x and high.x <= shoulders / 2 + 1e-4
        assert -depth / 2 - 1e-4 <= low.y and high.y <= depth / 2 + 1e-4
        assert high.x - low.x > 0.85 * shoulders and high.y - low.y > 0.7 * depth


def _colors(node) -> set:
    from panda3d.core import GeomVertexReader

    found = set()
    for part in node.findAllMatches("**/+GeomNode"):
        reader = GeomVertexReader(part.node().getGeom(0).getVertexData(), "color")
        while not reader.isAtEnd():
            found.add(tuple(round(v * 255) for v in reader.getData4())[:3])
    return found


def test_what_the_look_says_is_on_the_figure() -> None:
    def colors(**says):
        return _colors(Figure(Look(**({"gender": "male", "height": 1.7, "style": "short_boy"} | says)), 0.5, 0.26).node)

    plain = colors()
    assert colors3d.HAIRS["black"] in plain and colors3d.SKINS["light"] in plain
    assert colors3d.HAIRS["blond"] in colors(hair="blond") - plain
    assert colors3d.SKINS["tan"] in colors(skin="tan") - plain
    for says, color in (({"glasses": True}, colors3d.GLASSES), ({"mask": True}, colors3d.MASK), ({"watch": True}, colors3d.DIAL), ({"earrings": True}, colors3d.EARRING)):
        assert color in colors(**says) - plain, says
    for tone in ("roots", "streaks", "ends"):
        hair = {at for at in colors(hair="mint", tone=tone, second="violet") - colors(hair="mint")}
        assert any(sum(abs(a - b) for a, b in zip(color, colors3d.HAIRS["violet"])) < 30 for color in hair), tone
    assert colors3d.SHOE in plain and colors3d.GRADES[3] not in colors(grade=3)  # black shoes whatever the grade
    girl = {"gender": "female", "style": "ponytail"}
    assert colors3d.GRADES[3] in colors(**girl, grade=3) - colors(**girl)
    for socks, color in (("white", colors3d.SOCKS), ("dark", colors3d.DARK_SOCKS), ("tights", colors3d.TIGHTS)):
        assert color in colors(**girl, socks=socks)
    assert colors3d.CLIPS[4] in colors(**girl, bow=4) - colors(**girl) and colors3d.CLIPS[4] in colors(**girl, band=4) - colors(**girl)
    assert colors3d.BELT in plain - colors(untidy=True)  # the shirt hangs over it
    assert colors3d.CLIPS[1] in colors(gender="female", style="bob", clip=1) - colors(gender="female", style="bob")


def test_roots_are_on_the_crown_and_ends_at_the_tips() -> None:
    from panda3d.core import GeomVertexReader

    def heights(tone) -> list[float]:
        head = Figure(Look("female", 1.6, "bob", "blond", tone=tone, second="violet"), 0.4, 0.28).joints["head"]
        data = head.getChild(0).node().getGeom(0).getVertexData()
        at, tint, found = GeomVertexReader(data, "vertex"), GeomVertexReader(data, "color"), []
        while not at.isAtEnd():
            color, height = [v * 255 for v in tint.getData4()][:3], at.getData3().z
            if sum(abs(a - b) for a, b in zip(color, colors3d.HAIRS["violet"])) < 30:
                found.append(height)
        return found

    crown, tips, streaks = heights("roots"), heights("ends"), heights("streaks")
    assert min(crown) > 0.16 and max(tips) < 0.06  # over the chin
    assert min(streaks) < 0.03 and max(streaks) > 0.20
    assert not heights("plain")


def test_a_figure_faces_the_way_it_is_turned() -> None:
    """The toes and the hair at the back tell which way it faces."""
    root = NodePath("root")
    node = Figure(Look("female", 1.6, "ponytail"), *BODIES["female"]).node
    node.reparentTo(root)
    node.setH(person_heading(0.0))  # facing east on the map
    head, legs = (node.find(f"**/{name}").getTightBounds(root) for name in ("head", "foot_left"))
    assert head[0].x < legs[0].x and legs[1].x > 0.08 > -0.08 > head[0].x


def test_a_figure_made_a_step_at_a_time_is_the_same() -> None:
    look = Look("female", 1.6, "braids")
    whole, bit = Figure(look, 0.4, 0.28), Figure(look, 0.4, 0.28, at_once=False)
    assert bit.node is None
    steps = 1
    while not bit.step():
        assert bit.node is None
        steps += 1
    assert steps >= 10
    assert bit.node.getTightBounds() == whole.node.getTightBounds()
    assert [bit.node.find(f"**/{name}").isEmpty() for name in PARTS] == [False] * len(PARTS)


# --- in the view --------------------------------------------------------------------


def _view(npcs):
    """A View3D with only its people, over traffic of ``npcs``."""
    from frontend3d.view3d import View3D

    # (RF-3c: a restroom on its own: nobody getting up from a seat.)
    from school import School

    traffic = SimpleNamespace(trips=[SimpleNamespace(npc=npc, walker=None) for npc in npcs], outside=EntranceOnly())
    # (M5-3c: the view asks the school who walks and who gets up; nobody
    # goes out here.)
    school = SimpleNamespace(traffic={"mens": traffic}, floor_ways={}, outings=None)
    school.walkers = lambda: School.walkers(school)
    school.getting_up = lambda: School.getting_up(school)
    view = View3D(NodePath("render"), NodePath("camera"), SimpleNamespace(school=school))
    scene = SimpleNamespace(stall_manager=SimpleNamespace(restroom_id="mens"), traffics=lambda: [traffic])
    inside: list = []
    view.shown_npcs = lambda scene: dict.fromkeys(inside, 1)
    return view, scene, traffic, inside


def test_whoever_is_on_the_way_is_made_before_they_are_seen(monkeypatch) -> None:
    from frontend3d import view3d

    monkeypatch.setattr(view3d, "MAKING_S", 0.0)  # one step a frame
    npc = MaleNormalStudent("mens-npc-1", "")
    view, scene, _, inside = _view([npc])
    view._sync_npcs(scene, 1 / 60)
    assert view.figures["mens-npc-1"].node is None and not view.npcs
    for _ in range(40):
        view._sync_npcs(scene, 1 / 60)
    made = view.figures["mens-npc-1"].node
    assert made is not None and not view.npcs
    inside.append(npc)
    view._sync_npcs(scene, 1 / 60)
    assert view.npcs["mens-npc-1"].isAncestorOf(made)
    # One nobody has started on is whole when it is first seen.
    late = MaleNormalStudent("mens-npc-2", "")
    inside.append(late)
    view._sync_npcs(scene, 1 / 60)
    assert view.figures["mens-npc-2"].node is not None and not view.npcs["mens-npc-2"].isHidden()


def test_whoever_is_gone_is_let_go_and_a_new_game_gets_new_people() -> None:
    npc = MaleNormalStudent("mens-npc-1", "")
    view, scene, traffic, inside = _view([npc])
    inside.append(npc)
    view._sync_npcs(scene, 1 / 60)
    old = view.npcs["mens-npc-1"]
    again = FemaleNormalStudent("mens-npc-1", "")  # the same id in the next game
    traffic.trips = [SimpleNamespace(npc=again, walker=None)]
    inside[:] = [again]
    view._sync_npcs(scene, 1 / 60)
    assert old.isEmpty() and view.figures["mens-npc-1"].look.gender == "female"
    traffic.trips, inside[:] = [], []
    view._sync_npcs(scene, 1 / 60)
    assert not view.npcs and not view.figures and not view.facings and not view.motions and view.npc_root.getNumChildren() == 0
