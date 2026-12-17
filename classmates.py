"""The player's classmates at their desks (M4-4, the big map).

``FloorWays.seated`` says who sits where on a floor: in the player's class
(``FloorWays.home``) whoever of its roster (class_roster, M5-2a) is at their
desk, each of whom may get up, walk to a restroom as an NPC and sit down
there again; in the other classes only whoever came back while the player
looks. Whoever sits is an ``NPC`` too, but only for who they are
(``NPC.looks_like``): nothing walks or collides while they sit, the chair
does.
"""

from __future__ import annotations

# How many of the 35 seats (the player's own not among them) are sat in when
# the bell rings (the user): the others are out already.
CLASSMATES = 28
# Out of the chair: round towards the aisle, then up (the view shows it:
# frontend3d.desks3d). The NPC stands beside its chair, and waits that long.
TURN_OUT_S, STAND_UP_S = 0.5, 0.8
GET_UP_S = TURN_OUT_S + STAND_UP_S


__all__ = ["CLASSMATES", "GET_UP_S", "STAND_UP_S", "TURN_OUT_S"]
