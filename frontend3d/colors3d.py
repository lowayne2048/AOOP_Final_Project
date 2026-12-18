"""Every colour of the 3D view in one place (M1c-5): the boxes' by their kind
(A3: kept from the old Pygame first person), then each part of the school's,
the sky's and the people's. The interface over the view (hud3d, menu3d,
debug3d) has its own. How bright they are seen: lighting3d.
"""

from __future__ import annotations

Color = tuple[int, int, int]

# M1c-5 (the user): the low walls round the stairs' well, the roof's
# parapets and the inner side of every other; the hallways' and the stairs'
# terrazzo.
CEMENT: Color = (202, 201, 197)
TERRAZZO: Color = (182, 185, 186)
ROOF: Color = (160, 161, 159)

WALL_COLORS: dict[str, Color] = {
    "wall": (252, 247, 235),
    "partition": (182, 190, 200),
    "door": (176, 128, 86),
    "exit": (244, 232, 170),
    "sky": (150, 204, 242),  # outside, past the parapet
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
    "screen_wall": (252, 247, 235),
    # M1b: a classroom, the parapet, the stairs.
    "desk": (196, 160, 112),
    "chair": (120, 132, 150),
    "teacher_desk": (170, 130, 90),
    "blackboard": (52, 84, 66),
    "cabinet": (184, 176, 160),
    "classroom_door": (150, 182, 198),
    "parapet": (248, 242, 228),
    # M2a: a staircase's steps.
    # Every other step a little darker, so the steps are told apart.
    **{f"stair_up_{step}": TERRAZZO if step % 2 else (170, 173, 174) for step in range(1, 12)},
    **{f"stair_down_{step}": TERRAZZO if step % 2 else (170, 173, 174) for step in range(1, 12)},
    "landing_up": TERRAZZO,
    "landing_down": TERRAZZO,
    # M2b: the low walls round the well, the solid under the ground floor's
    # last flight, the roof's parapets.
    "well_wall_up": CEMENT,
    "well_wall_ground": CEMENT,
    "well_wall_down": CEMENT,
    "well_wall_front": CEMENT,
    "well_wall_landing_up": CEMENT,
    "well_wall_landing_down": CEMENT,
    "store": (248, 242, 228),
    "store_door": (88, 146, 200),
    "store_door_jamb": (64, 110, 156),
    "store_door_header": (64, 110, 156),
    "store_door_window": (150, 186, 206),
    "store_door_knob": (208, 208, 200),
    "stair_slab_up": (242, 236, 222),
    "stair_slab_down": (242, 236, 222),
    "stair_parapet": CEMENT,  # round the roof's ways down
    "stair_parapet_up": (248, 242, 228),
    "stair_parapet_down": (248, 242, 228),
    "stair_parapet_landing": (248, 242, 228),
    "stair_parapet_landing_down": (248, 242, 228),
    "roof_guard": CEMENT,
    "roof_parapet": CEMENT,
    # M1c-1: outside the ground floor ("planter": its mortar; the bricks are
    # scene3d's texture).
    "walkway": (186, 184, 176),
    "planter": (214, 202, 190),
    "planter_edge": (170, 104, 84),
    "planter_earth": (92, 72, 54),
    # M1b.1: a classroom window: the wall under and over it, the frame.
    "window_sill": (252, 247, 235),
    "vent_sill": (252, 247, 235),
    "vent_lintel": (252, 247, 235),
    "window_lintel": (252, 247, 235),
    "window_mullion": (168, 174, 182),
    "window_transom": (168, 174, 182),
    "door_header": (150, 156, 164),
    "door_mullion": (168, 174, 182),
}
FIXTURE_COLOR = (225, 228, 232)  # any other

# --- shared: paper, print, lamps, metal ----------------------------------------
PAPER: Color = (248, 248, 244)
PRINT: Color = (150, 154, 162)
LETTERS: Color = (70, 76, 88)
INKS: tuple[Color, ...] = ((214, 110, 96), (96, 142, 196), (226, 182, 84), (116, 168, 112), (150, 124, 182))
LAMP: Color = (236, 238, 240)
GLOW: Color = (255, 255, 248)  # tubes, light panels
WHITE: Color = (255, 255, 255)
ALUMINIUM: Color = (214, 222, 226)  # window frames
GLASS, GLASS_SHINE = (214, 234, 246), (255, 255, 255)

# --- the classrooms ------------------------------------------------------------
CLASSROOM_WOOD, CLASSROOM_WOOD_EDGE = (214, 172, 116), (190, 144, 90)
CLASSROOM_STEEL, CLASSROOM_STEEL_DARK = (166, 182, 194), (128, 146, 160)
CLASSROOM_RUBBER: Color = (62, 64, 70)
CLASSROOM_BOARD: Color = (56, 108, 84)
CLASSROOM_CHALKS: tuple[Color, ...] = ((246, 246, 242), (246, 246, 242), (240, 214, 110), (236, 160, 160))
CLASSROOM_PODIUM, CLASSROOM_PODIUM_DARK = (212, 166, 110), (176, 130, 82)
CLASSROOM_LOCKER, CLASSROOM_LOCKER_DOOR, CLASSROOM_LOCKER_GAP = (178, 194, 202), (200, 214, 220), (120, 136, 148)
CLASSROOM_DOOR, CLASSROOM_DOOR_EDGE, CLASSROOM_DOOR_FRAME = (140, 186, 196), (114, 162, 174), (104, 148, 162)
CLASSROOM_FELT: Color = (116, 148, 116)
CLASSROOM_CURTAIN, CLASSROOM_CURTAIN_FOLD = (250, 240, 214), (232, 216, 180)
CLASSROOM_BAGS: tuple[Color, ...] = ((52, 66, 104), (64, 68, 76), (112, 62, 60), (60, 92, 88))
# Pale ones, no green (the user).
CLASSROOM_BOOKS: tuple[Color, ...] = ((172, 204, 232), (196, 218, 238), (238, 228, 204), (238, 202, 200), (208, 202, 232))
CLASSROOM_RULED, CLASSROOM_MARGIN = (176, 202, 226), (232, 168, 166)
CLASSROOM_CHALK_TEXT: Color = (226, 234, 228)
CLASSROOM_CHALK_BOX: Color = (222, 206, 160)
CLASSROOM_ERASER: Color = (84, 96, 120)
CLASSROOM_TITLE: Color = (252, 248, 226)
CLASSROOM_TIMETABLE: Color = (130, 134, 142)
CLASSROOM_SPEAKER, CLASSROOM_SPEAKER_CLOTH = (222, 216, 202), (120, 116, 108)

# --- the hallways --------------------------------------------------------------
HALLWAY_METAL, HALLWAY_METAL_DARK = (176, 182, 190), (128, 134, 144)
HALLWAY_MENS, HALLWAY_WOMENS = (62, 116, 190), (214, 92, 112)
HALLWAY_HOSE, HALLWAY_HOSE_DARK, HALLWAY_ALARM = (204, 62, 54), (150, 40, 36), (236, 84, 70)
HALLWAY_PLATE: Color = (250, 250, 248)
HALLWAY_FELT: Color = (126, 152, 178)

# --- the restrooms -------------------------------------------------------------
# The doors by whose restroom it is, so one sees at once which one this is
# (they change sides from floor to floor); the boards between them the same.
RESTROOM_DOORS: dict[str, Color] = {"mens": (150, 188, 218), "womens": (236, 172, 186)}
RESTROOM_BOARD, RESTROOM_BOARD_EDGE = (246, 238, 220), (206, 214, 218)
RESTROOM_STEEL, RESTROOM_STEEL_DARK = (190, 196, 204), (120, 126, 136)
RESTROOM_CHINA, RESTROOM_CHINA_INSIDE, RESTROOM_WATER = (246, 248, 250), (228, 234, 238), (190, 214, 226)
RESTROOM_COUNTER: Color = (222, 212, 194)
RESTROOM_TILES: Color = (244, 240, 230)
RESTROOM_TILE_TRIM: Color = (132, 186, 190)
RESTROOM_FLOOR: Color = (192, 200, 200)
RESTROOM_PAPER: Color = (252, 252, 250)
RESTROOM_MIRROR: Color = (196, 222, 232)
RESTROOM_CEILING_TILE, RESTROOM_CEILING_BAR = (250, 248, 242), (224, 222, 214)
RESTROOM_SOAP: Color = (240, 196, 110)

# --- the planter ---------------------------------------------------------------
GARDEN_LEAVES: tuple[Color, ...] = ((118, 178, 84), (136, 194, 96), (102, 164, 82))
GARDEN_SHRUB: Color = (104, 170, 84)
GARDEN_BUSH: Color = (110, 168, 88)
GARDEN_GRASS: tuple[Color, ...] = ((92, 152, 70), (110, 170, 80), (80, 136, 66))
GARDEN_FLOWERS: tuple[Color, ...] = ((244, 214, 72), (248, 226, 104), (246, 244, 236))
GARDEN_BARK: Color = (156, 124, 94)
GARDEN_BOARD, GARDEN_BOARD_FRAME, GARDEN_BOARD_FOOT = (238, 238, 234), (150, 156, 164), (150, 156, 164)
GARDEN_PAPERS: tuple[Color, ...] = ((250, 250, 246), (246, 226, 150), (190, 216, 236), (240, 190, 180))

# --- the sky and what is far away ----------------------------------------------
# Up the sky: how high (degrees over the horizon), its color there.
SKY: tuple[tuple[float, Color], ...] = (
    (-90, (214, 232, 226)),
    (-1, (214, 232, 226)),
    (0, (222, 240, 248)),
    (6, (200, 230, 248)),
    (16, (160, 210, 245)),
    (34, (116, 182, 238)),
    (60, (84, 156, 226)),
    (90, (72, 142, 218)),
)
HORIZON: Color = SKY[2][1]
CLOUD, CLOUD_FOOT = (255, 255, 255), (226, 238, 248)
TOWN_LAWN: Color = (168, 204, 124)
TOWN_WALLS: tuple[Color, ...] = ((244, 236, 218), (232, 222, 206), (222, 230, 232), (240, 224, 206), (236, 236, 230))
TOWN_ROOFS: tuple[Color, ...] = ((204, 124, 98), (126, 152, 172), (176, 140, 112), (150, 160, 162), (122, 168, 156))
TOWN_TREES: tuple[Color, ...] = ((124, 178, 98), (110, 164, 92), (140, 190, 108))
TOWN_WINDOW: Color = (150, 180, 200)

# --- M1c-6: the campus (campus3d; nothing there is lit: these are as seen
# on a face in the sun, campus3d darkens the others) ---------------------------
CAMPUS_PAVING: Color = (206, 202, 192)
CAMPUS_LAWN: Color = (156, 192, 112)
CAMPUS_WOODS: Color = (132, 174, 98)  # the ecology area's ground
CAMPUS_ASPHALT: Color = (146, 146, 148)
CAMPUS_LINE: Color = (244, 244, 240)
CAMPUS_RAIL: Color = (92, 98, 104)  # the courts' fences
# M1c-6g (the user, as 校門參考.jpg): the wall orange-red brick: its mortar
# (the bricks scene3d's texture of CAMPUS_BRICK times it), the pillars'
# caps, the bars and the gates.
CAMPUS_WALL: Color = (232, 222, 208)
CAMPUS_BRICK = (0.86, 0.46, 0.30)
CAMPUS_WALL_CAP: Color = (214, 208, 196)
CAMPUS_IRON: Color = (66, 70, 74)

# M1c-6c: the buildings. A palette: the walls, the bands at each floor and
# round the foot, the glass, the open hallways' shade, their columns.
# The courtyard group one palette, pale grey-white as the reference
# (校門參考.jpg; the user); the others Claude's (the user left it to Claude):
# cream with terracotta bands, brick with cream, the gymnasium's grey.
CAMPUS_PALETTES: dict[str, dict[str, Color]] = {
    "courtyard": {"wall": (238, 240, 240), "band": (214, 220, 224), "glass": (158, 188, 210),
                  "shade": (168, 176, 186), "column": (232, 236, 238), "foot": (196, 202, 206)},
    "cream": {"wall": (240, 230, 210), "band": (204, 148, 116), "glass": (150, 180, 200),
              "shade": (176, 168, 158), "column": (236, 226, 206), "foot": (184, 138, 112)},
    "brick": {"wall": (190, 118, 94), "band": (236, 226, 208), "glass": (150, 180, 200),
              "shade": (150, 110, 96), "column": (232, 222, 204), "foot": (150, 96, 80)},
    "hall": {"wall": (226, 226, 222), "band": (176, 186, 194), "glass": (150, 180, 200),
             "shade": (176, 180, 184), "column": (220, 220, 216), "foot": (170, 174, 178)},
}
CAMPUS_ROOF: Color = (204, 204, 200)  # a flat roof's top
CAMPUS_VAULT: Color = (118, 150, 172)  # a hall's arched metal roof
CAMPUS_SHED_ROOF: Color = (118, 162, 150)
CAMPUS_POST: Color = (150, 156, 164)
CAMPUS_TANK: Color = (214, 218, 222)  # a stainless water tank on a roof
CLOCK_FACE, CLOCK_RIM, CLOCK_HANDS = (248, 248, 242), (120, 126, 132), (54, 58, 66)
# M1c-6d: the track, the pitch inside it, the courts (round the lines, in
# them).
TRACK: Color = (196, 104, 82)
CAMPUS_FIELD: Color = (122, 178, 96)
COURT_COLORS: dict[str, tuple[Color, Color]] = {
    "tennis": ((96, 150, 112), (74, 124, 156)),
    "basketball": ((96, 150, 112), (192, 112, 92)),
    "volleyball": ((96, 150, 112), (214, 156, 96)),
}
COURT_NET: Color = (64, 68, 74)
COURT_RIM: Color = (226, 110, 52)
# M1c-6e: what grows on the campus (its leaves, bark and shrubs are the
# planter's GARDEN_*), the tree pits, the benches, the pond.
CAMPUS_PIT: Color = (204, 200, 190)
CAMPUS_EARTH: Color = (124, 96, 72)
CAMPUS_FLOWERS: tuple[Color, ...] = ((236, 92, 116), (246, 206, 72), (244, 240, 232), (214, 120, 196), (240, 150, 70))
CAMPUS_BENCH: Color = (176, 132, 92)
POND_WATER: Color = (112, 168, 196)
POND_STONE: Color = (176, 172, 164)

# --- the rest ------------------------------------------------------------------
SUNLIGHT: Color = (255, 246, 208)  # its patches on a classroom's floor
GROUND_COLOR: Color = (196, 192, 182)  # under the building (M1c-6b: paved, as the campus round it)
FLOOR_COLOR: Color = (188, 184, 171)  # a room's tiles
CEILING_COLOR: Color = (255, 251, 242)

# --- people --------------------------------------------------------------------
# The pupils' looks (looks3d): skins and hair from the most common on; their
# uniform; a grade's color (its floor's) on the scarf and the hair's ties.
SKINS: dict[str, Color] = {
    "fair": (252, 226, 206),
    "light": (246, 212, 186),
    "medium": (232, 192, 160),
    "tan": (206, 160, 124),
    "deep": (146, 102, 76),
}
HAIRS: dict[str, Color] = {
    "black": (52, 50, 58),
    "brown_black": (72, 56, 50),
    "brown": (112, 76, 54),
    "chestnut": (126, 80, 60),
    "light_brown": (160, 116, 76),
    "ash": (152, 140, 106),
    "blond": (230, 204, 138),
    "orange": (204, 120, 96),
    "wine": (116, 58, 60),
    "pink": (236, 172, 164),
    "mint": (168, 214, 198),
    "lime": (190, 202, 142),
    "teal": (108, 146, 158),
    "navy": (62, 66, 98),
    "violet": (122, 88, 134),
}
EYES: tuple[Color, ...] = (  # brown, light brown, grey, blue, green, amber, red
    (70, 54, 48), (96, 68, 48), (66, 70, 84), (72, 98, 154), (78, 128, 106), (172, 124, 58), (142, 70, 60),
)
EYE_WHITE, EYE_SHINE, LASHES = (252, 252, 252), (255, 255, 255), (48, 40, 44)
LIPS: Color = (196, 108, 98)
BLUSH: Color = (250, 186, 170)
BLOUSE: Color = (252, 252, 250)
SAILOR, SAILOR_LINE = (54, 84, 78), (244, 246, 240)
PLEATS, PLEATS_UNDER = (56, 80, 76), (34, 46, 46)
BLACK_TROUSERS, BELT, BUCKLE = (50, 52, 60), (40, 38, 40), (188, 190, 190)
BUTTON: Color = (206, 208, 206)
SOCKS, DARK_SOCKS, TIGHTS = (250, 250, 250), (48, 50, 60), (62, 56, 60)
SHOE, SOLE = (44, 42, 46), (30, 28, 30)  # black leather
GLASSES: Color = (52, 50, 56)
MASK: Color = (236, 244, 248)
WATCH, DIAL = (52, 54, 62), (222, 228, 230)
CLIPS: tuple[Color, ...] = (  # hair clips, bands, bows
    (232, 120, 140), (240, 196, 84), (120, 176, 216), (246, 246, 244), (190, 52, 66), (44, 44, 54),
)
EARRING: Color = (232, 204, 120)
GRADES: dict[int, Color] = {1: (196, 72, 72), 2: (70, 116, 168), 3: (92, 150, 92)}

# M4-4: in a pupil's hands.
PHONE, PHONE_LIGHT = (34, 36, 42), (150, 190, 226)
