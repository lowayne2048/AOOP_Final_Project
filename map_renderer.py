from pathlib import Path

import pygame

from game_map import GameMap
from map_data import (
    CLASSROOM_CENTERS,
    CLASSROOM_DOOR_OFFSET,
    CLASSROOM_DOOR_WIDTH,
    HALLWAY_FLOOR_TOP,
    HALLWAY_WORLD_SIZE,
    STAIR_HALF_WIDTH,
    STAIR_POSITIONS,
    Fixture,
    floor_label,
    restroom_kind,
)
from gender import Gender
from stall import Availability, EventCode

NPC_COLORS = {
    Gender.MALE: (125, 165, 215),
    Gender.FEMALE: (230, 155, 190),
}
NPC_OUTLINE = (40, 45, 55)

# Noto Sans TC (SIL Open Font License, see assets/fonts/OFL.txt): the default
# pygame font has no Chinese characters, which NPCs speak in.
MESSAGE_FONT_PATH = Path(__file__).parent / "assets" / "fonts" / "NotoSansTC-VF.ttf"


# How far a stall's label may reach beyond its fixture (px).
LABEL_MARGIN = 60
# Fixtures seen from above (M1b.1: built once, not for each fixture drawn).
FIXTURE_COLORS = {
    "stall": (220, 220, 210),
    "sink": (135, 195, 205),
    "urinal": (225, 230, 230),
    "urinal_accessible": (225, 230, 230),
    "rail": (150, 156, 164),
    "faucet": (160, 166, 172),
    "window": (205, 232, 245),
    "closet_door": (133, 91, 60),
    "urinal_screen": (150, 156, 164),
    "sink_screen": (150, 156, 164),
    "mirror": (170, 190, 204),
    "screen_wall": (95, 99, 106),
    # M1b: the big map.
    "desk": (196, 160, 112),
    "chair": (120, 132, 150),
    "teacher_desk": (170, 130, 90),
    "blackboard": (52, 84, 66),
    "cabinet": (184, 176, 160),
    "classroom_door": (150, 178, 190),
    "parapet": (150, 156, 164),
    # M2a: a staircase's steps (map_data.Step), lighter the higher.
    **{f"stair_up_{step}": (150 + 5 * step, 152 + 5 * step, 154 + 5 * step) for step in range(1, 12)},
    **{f"stair_down_{step}": (150 - 6 * step, 152 - 6 * step, 154 - 6 * step) for step in range(1, 12)},
    "landing_up": (215, 218, 222),
    "landing_down": (80, 84, 88),
    # M2b: the low walls round the well, the solid under the ground floor's
    # last flight, the roof's parapets and low wall round the way down.
    "well_wall_up": (110, 116, 124),
    "well_wall_ground": (110, 116, 124),
    "well_wall_down": (110, 116, 124),
    "well_wall_front": (110, 116, 124),
    "well_wall_landing_up": (110, 116, 124),
    "well_wall_landing_down": (110, 116, 124),
    "store": (120, 124, 130),
    "stair_parapet": (150, 156, 164),
    "stair_parapet_up": (150, 156, 164),
    "stair_parapet_down": (150, 156, 164),
    "stair_parapet_landing": (150, 156, 164),
    "stair_parapet_landing_down": (150, 156, 164),
    "roof_guard": (110, 116, 124),
    "roof_parapet": (150, 156, 164),
    "planter": (104, 140, 92),  # M1c-1
    # M1b.1: a classroom window, seen from above as a pane in the wall.
    "window_sill": (205, 232, 245),
    "vent_sill": (205, 232, 245),
}


class MapRenderer:
    def __init__(self) -> None:
        self.font = pygame.font.Font(None, 24)
        self.small_font = pygame.font.Font(None, 18)
        self._spot_glows: dict[int, pygame.Surface] = {}
        # For messages that may be Chinese (what NPCs say).
        self.message_font = (
            pygame.font.Font(MESSAGE_FONT_PATH, 20)
            if MESSAGE_FONT_PATH.exists()
            else self.font
        )

    def draw(self, surface: pygame.Surface, game_map: GameMap) -> None:
        data = game_map.data
        surface.fill(data.background)

        if data.name == "Exploration":
            pygame.draw.rect(surface, (198, 218, 228), (380, 100, 170, 190))
            pygame.draw.rect(surface, (235, 211, 221), (560, 100, 170, 190))
            self._text(surface, "MEN", (465, 145), (35, 65, 75))
            self._text(surface, "WOMEN", (645, 145), (90, 45, 65))
        else:
            self._text(surface, data.name, (400, 72), (45, 55, 65))

        for wall in game_map.walls:
            pygame.draw.rect(surface, (65, 68, 74), wall)

        # M1b.1: a whole floor is drawn only where it is seen (FloorScene):
        # what is wholly outside that (labels and all) is not drawn at all.
        seen = surface.get_clip().inflate(2 * LABEL_MARGIN, 2 * LABEL_MARGIN)
        for step in data.steps:  # M2a
            if step.kind in FIXTURE_COLORS and seen.colliderect(step.rect):
                pygame.draw.rect(surface, FIXTURE_COLORS[step.kind], step.rect)
                pygame.draw.rect(surface, (120, 124, 130), step.rect, 1)
        for fixture_data, rect in zip(data.fixtures, game_map.fixtures):
            if seen.colliderect(rect):
                self._draw_fixture(surface, fixture_data, rect)

        if game_map.stall_manager is not None:
            self._draw_stalls(surface, game_map)

        for door in data.doors:
            pygame.draw.rect(surface, (225, 190, 110), door.rect, border_radius=4)

        if data.name == "Exploration":
            for door in data.doors:
                self._text(surface, "E", door.rect_center, (55, 45, 25))
        else:
            for door in data.doors:
                self._text(surface, "EXIT", (door.rect_center[0], 520), (55, 45, 25))

    def draw_player_spot(self, surface: pygame.Surface, centre: tuple[float, float], radius: int) -> None:
        """R1d-3c-2d: a circle glowing white on the floor, where the player
        may line up."""
        glow = self._spot_glows.get(radius)
        if glow is None:
            size = 2 * (radius + 6)
            glow = pygame.Surface((size, size), pygame.SRCALPHA)
            middle = (size // 2, size // 2)
            for grow, alpha in ((6, 30), (4, 50), (2, 80)):
                pygame.draw.circle(glow, (255, 255, 255, alpha), middle, radius + grow)
            pygame.draw.circle(glow, (255, 255, 255, 70), middle, radius - 2)
            pygame.draw.circle(glow, (255, 255, 255, 230), middle, radius, 2)
            self._spot_glows[radius] = glow
        surface.blit(glow, glow.get_rect(center=(round(centre[0]), round(centre[1]))))

    def draw_npc(self, surface: pygame.Surface, rect: pygame.Rect, gender: Gender) -> None:
        """An NPC: a lighter square than the player, with an outline."""
        pygame.draw.rect(surface, NPC_COLORS[gender], rect)
        pygame.draw.rect(surface, NPC_OUTLINE, rect, 2)

    def draw_hallway(
        self,
        surface: pygame.Surface,
        game_map: GameMap,
        camera_x: float,
    ) -> None:
        surface.fill((205, 218, 228))
        width, height = HALLWAY_WORLD_SIZE
        floor_y = 500
        pygame.draw.rect(
            surface,
            (190, 177, 150),
            pygame.Rect(round(-camera_x), floor_y, width, height - floor_y),
        )
        pygame.draw.line(
            surface,
            (100, 105, 110),
            (round(-camera_x), floor_y),
            (round(width - camera_x), floor_y),
            6,
        )

        for number, center_x in CLASSROOM_CENTERS:
            x = round(center_x - 170 - camera_x)
            room = pygame.Rect(x, 170, 340, 300)
            pygame.draw.rect(surface, (224, 222, 207), room)
            pygame.draw.rect(surface, (75, 82, 90), room, 4)
            for offset in (-CLASSROOM_DOOR_OFFSET, CLASSROOM_DOOR_OFFSET):
                door = pygame.Rect(
                    round(center_x + offset - CLASSROOM_DOOR_WIDTH // 2 - camera_x),
                    420,
                    CLASSROOM_DOOR_WIDTH,
                    80,
                )
                pygame.draw.rect(surface, (142, 106, 75), door)
                pygame.draw.rect(surface, (75, 82, 90), door, 3)
            self._text(surface, f"Class {number}", (round(center_x - camera_x), 250), (35, 40, 45))

        for x in STAIR_POSITIONS:
            stair = pygame.Rect(round(x - STAIR_HALF_WIDTH - camera_x), 460, 2 * STAIR_HALF_WIDTH, 40)
            pygame.draw.rect(surface, (165, 170, 178), stair)
            pygame.draw.rect(surface, (70, 75, 82), stair, 3)
        # Each way onto the stairs: a lighter half of the staircase, with
        # the floor it leads to; a staircase with no way up (top floor) or
        # down (ground floor) keeps that half plain.
        for entrance in game_map.data.stairs:
            left = round(entrance.rect[0] - camera_x)
            half = pygame.Rect(left, 463, entrance.rect[2], HALLWAY_FLOOR_TOP - 463)
            pygame.draw.rect(surface, (205, 208, 214), half)
            pygame.draw.rect(surface, (70, 75, 82), half, 2)
            arrow = "UP" if entrance.goes_up else "DN"
            self._small_text(surface, arrow, (half.centerx, half.y + 10))
            self._small_text(surface, floor_label(entrance.to_floor), (half.centerx, half.y + 26))

        for door in game_map.data.doors:
            rect = pygame.Rect(
                round(door.rect[0] - camera_x),
                door.rect[1],
                door.rect[2],
                door.rect[3],
            )
            pygame.draw.rect(surface, (170, 199, 205), rect)
            pygame.draw.rect(surface, (55, 75, 82), rect, 3)
            label = "MEN" if restroom_kind(door.destination) == "mens" else "WOMEN"
            self._text(surface, label, rect.center, (35, 45, 50))

        self._text(
            surface,
            "School Hallway",
            (surface.get_width() // 2, 55),
            (35, 45, 55),
        )

    def _draw_fixture(
        self,
        surface: pygame.Surface,
        fixture: Fixture,
        rect: pygame.Rect,
    ) -> None:
        colors = FIXTURE_COLORS
        if fixture.kind in ("window_lintel", "window_mullion", "window_transom", "vent_lintel"):
            return  # M1b.1: inside the window (window_sill draws it)
        if fixture.kind in ("partition_foot", "toilet_tank"):
            # Under a partition (R1d-1.2), part of the toilet (R1d-1.4):
            # not drawn from above.
            return
        if min(rect.size) <= 4 or fixture.kind in ("screen_wall", "window_sill", "vent_sill"):
            # Thin things on a wall (R1d-1): no outline, it would hide them.
            pygame.draw.rect(surface, colors[fixture.kind], rect)
            return
        pygame.draw.rect(surface, colors[fixture.kind], rect, border_radius=4)
        pygame.draw.rect(surface, (75, 80, 85), rect, 2, border_radius=4)
        if fixture.kind == "stall":
            label = self.small_font.render(fixture.label, True, (45, 45, 45))
            surface.blit(label, label.get_rect(center=rect.center))

    def _draw_stalls(self, surface: pygame.Surface, game_map: GameMap) -> None:
        if game_map.stall_manager is None:
            return

        for stall in game_map.stall_manager.stalls.values():
            door = pygame.Rect(stall.door_rect)
            corners = [
                (round(x), round(y))
                for x, y in stall.door.corners
            ]
            pygame.draw.polygon(surface, (133, 91, 60), corners)
            pygame.draw.polygon(surface, (55, 58, 63), corners, 2)
            handle = corners[1]
            pygame.draw.circle(surface, (230, 205, 145), handle, 2)

            if stall.availability is Availability.OUT_OF_ORDER:
                self._draw_badge(
                    surface,
                    "OUT OF ORDER",
                    (door.right + 92, door.centery),
                    (165, 58, 52),
                )
            elif stall.availability is Availability.CLEANING:
                self._draw_badge(
                    surface,
                    "CLEANING",
                    (door.right + 92, door.centery),
                    (190, 137, 40),
                )

            if stall.occupant is not None:
                for index, clue in enumerate(stall.occupant.visible_clues):
                    clue_position = (door.right + 22 + index * 36, door.top + 10)
                    if clue is EventCode.SMOKE:
                        pygame.draw.circle(
                            surface,
                            (145, 148, 151),
                            clue_position,
                            5,
                        )
                        pygame.draw.circle(
                            surface,
                            (165, 168, 170),
                            (clue_position[0] + 8, clue_position[1] - 5),
                            4,
                        )
                    else:
                        self._draw_badge(
                            surface,
                            clue.name,
                            clue_position,
                            (112, 115, 118),
                        )

    def _draw_badge(
        self,
        surface: pygame.Surface,
        text: str,
        position: tuple[int, int],
        color: tuple[int, int, int],
    ) -> None:
        label = self.small_font.render(text, True, (255, 255, 255))
        box = label.get_rect(center=position).inflate(10, 6)
        pygame.draw.rect(surface, color, box, border_radius=3)
        surface.blit(label, label.get_rect(center=box.center))

    def _text(
        self,
        surface: pygame.Surface,
        text: str,
        position: tuple[int, int],
        color: tuple[int, int, int],
    ) -> None:
        label = self.font.render(text, True, color)
        surface.blit(label, label.get_rect(center=position))

    def _small_text(self, surface: pygame.Surface, text: str, position: tuple[int, int]) -> None:
        label = self.small_font.render(text, True, (35, 40, 45))
        surface.blit(label, label.get_rect(center=position))
