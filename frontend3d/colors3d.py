"""The colour of each kind of thing in the 3D view (A3: kept from the old
Pygame first person, which had them first)."""

from __future__ import annotations

Color = tuple[int, int, int]

WALL_COLORS: dict[str, Color] = {
    "wall": (196, 204, 212),
    "partition": (182, 190, 200),
    "door": (176, 128, 86),
    "exit": (244, 232, 170),
    "sky": (170, 206, 236),  # outside, past the parapet
}
FIXTURE_COLORS: dict[str, Color] = {
    "stall": (238, 240, 244),
    "toilet_tank": (232, 236, 240),
    "sink": (214, 222, 230),
    "urinal": (230, 234, 238),
    "urinal_accessible": (226, 232, 238),
    "rail": (150, 156, 164),
    "faucet": (168, 174, 182),
    "window": (236, 244, 248),
    # Looks like any stall door (R1d-1.1).
    "closet_door": (176, 128, 86),
    "urinal_screen": (200, 206, 212),
    # R1d-1.2: a screen between the sink and the accessible urinal, the
    # metal feet under the partitions, a mirror (no reflection) over the
    # sink, V5's low wall inside the entrance.
    "sink_screen": (200, 206, 212),
    "partition_foot": (140, 146, 154),
    "mirror": (170, 190, 204),
    "screen_wall": (196, 204, 212),
    # M1b: a classroom, the parapet, the stairs.
    "desk": (196, 160, 112),
    "chair": (120, 132, 150),
    "teacher_desk": (170, 130, 90),
    "blackboard": (52, 84, 66),
    "cabinet": (184, 176, 160),
    "classroom_door": (150, 182, 198),
    "parapet": (206, 210, 214),
    # M2a: a staircase's steps.
    # Every other step a little darker, so the steps are told apart.
    **{f"stair_up_{step}": (206, 208, 210) if step % 2 else (184, 186, 190) for step in range(1, 12)},
    **{f"stair_down_{step}": (196, 198, 202) if step % 2 else (174, 176, 180) for step in range(1, 12)},
    "landing_up": (190, 194, 198),
    "landing_down": (176, 180, 184),
    # M2b: the low walls round the well, the solid under the ground floor's
    # last flight, the roof's parapets.
    "well_wall_up": (186, 192, 200),
    "well_wall_ground": (186, 192, 200),
    "well_wall_down": (186, 192, 200),
    "well_wall_front": (186, 192, 200),
    "well_wall_landing_up": (186, 192, 200),
    "well_wall_landing_down": (186, 192, 200),
    "store": (206, 210, 214),
    "store_door": (88, 146, 200),
    "store_door_jamb": (64, 110, 156),
    "store_door_header": (64, 110, 156),
    "store_door_window": (150, 186, 206),
    "store_door_knob": (208, 208, 200),
    "stair_slab_up": (196, 198, 202),
    "stair_slab_down": (196, 198, 202),
    "stair_parapet": (206, 210, 214),
    "stair_parapet_up": (206, 210, 214),
    "stair_parapet_down": (206, 210, 214),
    "stair_parapet_landing": (206, 210, 214),
    "stair_parapet_landing_down": (206, 210, 214),
    "roof_guard": (186, 192, 200),
    # M1c-1: outside the ground floor ("planter": its mortar; the bricks are
    # scene3d's texture).
    "walkway": (188, 188, 184),
    "planter": (214, 202, 190),
    "planter_edge": (170, 104, 84),
    "planter_earth": (92, 72, 54),
    # M1b.1: a classroom window: the wall under and over it, the frame.
    "window_sill": (196, 204, 212),
    "vent_sill": (196, 204, 212),
    "vent_lintel": (196, 204, 212),
    "window_lintel": (196, 204, 212),
    "window_mullion": (168, 174, 182),
    "window_transom": (168, 174, 182),
    "door_header": (150, 156, 164),
    "door_mullion": (168, 174, 182),
}
FIXTURE_COLOR = (225, 228, 232)  # any other
