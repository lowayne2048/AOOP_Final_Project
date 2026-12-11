import time

import pygame

from debug_tools import FRAME_S, DebugTools
from floor_plan import floor_plan
from layout_prototypes import LayoutPrototype
from map_data import HOME_FLOOR, SCREEN_SIZE
from map_renderer import MapRenderer
from scenarios import Scenario
from scenes import SceneManager

# R1c: after the player stops dragging the window's edge for this long, the
# window is brought to the screen's shape (16:9). Not while dragging: it
# would fight the window manager.
ASPECT_SETTLE_S = 0.25
# The window is never made smaller than this.
MIN_WINDOW_SIZE = (320, 180)


def aspect_locked_size(
    size: tuple[int, int], before: tuple[int, int]
) -> tuple[int, int]:
    """The 16:9 size nearest to what the player dragged the window to:
    the side they changed more (relative to ``before``) is kept."""
    width, height = size
    ratio = SCREEN_SIZE[0] / SCREEN_SIZE[1]
    width_change = abs(width - before[0]) / max(1, before[0])
    height_change = abs(height - before[1]) / max(1, before[1])
    if width_change >= height_change:
        height = round(width / ratio)
    else:
        width = round(height * ratio)
    if width < MIN_WINDOW_SIZE[0] or height < MIN_WINDOW_SIZE[1]:
        return MIN_WINDOW_SIZE
    return (width, height)


class Game:
    def __init__(
        self,
        *,
        debug_stalls: bool = False,
        debug: bool = False,
        seed: int | None = None,
        speed: int = 1,
        scenario: Scenario | None = None,
        layout: LayoutPrototype | None = None,
        big_map: str | None = None,
    ) -> None:
        """``big_map`` (M1b): start at the desk of a boy (\"male\") or a girl
        (\"female\") on 2F of the big map."""
        pygame.init()
        self.screen = pygame.display.set_mode(SCREEN_SIZE, pygame.RESIZABLE)
        pygame.display.set_caption("Toilet Waiting Simulator")
        self.clock = pygame.time.Clock()
        self.logical_surface = pygame.Surface(SCREEN_SIZE)
        self.renderer = MapRenderer()
        # 07T-2b: a scenario brings its own seed unless one is given.
        if scenario is not None and seed is None:
            seed = scenario.seed
        self.scene_manager = SceneManager(
            self.renderer,
            debug_stalls=debug_stalls,
            npc_traffic=True,
            rng_seed=seed,
            scenario=scenario,
            layout=layout,
            floor_plan=floor_plan(HOME_FLOOR) if big_map is not None else None,
        )
        # 07T-2a: developer tools, only when asked for.
        self.debug = DebugTools(seed=seed, speed=speed) if debug else None
        if scenario is not None:
            # Straight into it, urgency frozen (key 6 turns it back on).
            self.scene_manager.urgency_frozen = True
            if self.debug is not None:
                self.debug.freeze_urgency = True
            self.scene_manager.start_game(scenario.gender)
        if layout is not None:
            # R1d-1: straight into the layout, in first person, urgency
            # frozen (key 6 turns it back on).
            self.scene_manager.urgency_frozen = True
            if self.debug is not None:
                self.debug.freeze_urgency = True
            self.scene_manager.first_person = True
            self.scene_manager.start_game("male")
        if big_map is not None:
            # M1b: in first person, urgency frozen (key 6 turns it back on).
            self.scene_manager.urgency_frozen = True
            if self.debug is not None:
                self.debug.freeze_urgency = True
            self.scene_manager.first_person = True
            self.scene_manager.start_game(big_map)
        self.running = True
        # R1c: the window's size before the player started dragging its
        # edge, and when they last moved it (None when not resizing).
        self._resize_from: tuple[int, int] | None = None
        self._resized_at = 0.0
        self._maximized = False

    def run(self) -> None:
        while self.running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    if self._resize_from is None:
                        self._resize_from = self.screen.get_size()
                    self._resized_at = time.monotonic()
                    self.screen = pygame.display.set_mode(event.size, pygame.RESIZABLE)
                elif event.type == pygame.WINDOWMAXIMIZED:
                    self._maximized = True
                elif event.type == pygame.WINDOWRESTORED:
                    self._maximized = False
                elif event.type == pygame.MOUSEBUTTONDOWN:
                    self.scene_manager.handle_event(
                        event,
                        self._logical_mouse_position(event.pos),
                    )
                elif (
                    event.type == pygame.KEYDOWN
                    and self.debug is not None
                    and self.debug.handle_key(event.key, self.scene_manager)
                ):
                    pass
                else:
                    self.scene_manager.handle_event(event)

            dt = self.clock.tick(60) / 1000
            logical_mouse_position = self._logical_mouse_position(pygame.mouse.get_pos())
            pressed_keys = pygame.key.get_pressed()
            self._settle_window_shape()
            # R1c: turning runs on real time, also while the debug clock
            # is paused.
            self.scene_manager.turn_view(dt, pressed_keys)
            if self.debug is None:
                self.scene_manager.update(dt, pressed_keys, logical_mouse_position)
            else:
                # Fixed frames, as in the tests: several per drawn frame
                # when faster, none while paused.
                for _ in range(self.debug.clock.frames(dt)):
                    self.scene_manager.update(
                        FRAME_S, pressed_keys, logical_mouse_position
                    )
            self.scene_manager.render(self.logical_surface)
            if self.debug is not None:
                self.debug.draw(self.logical_surface, self.scene_manager)
            self._present_scaled()
            pygame.display.flip()

        pygame.quit()

    def _settle_window_shape(self) -> None:
        """Bring a window the player has finished resizing to 16:9 (R1c).
        A maximized window keeps the screen's size (black bars)."""
        if self._resize_from is None:
            return
        if time.monotonic() - self._resized_at < ASPECT_SETTLE_S:
            return
        before, self._resize_from = self._resize_from, None
        if self._maximized:
            return
        size = self.screen.get_size()
        locked = aspect_locked_size(size, before)
        if locked != size:
            self.screen = pygame.display.set_mode(locked, pygame.RESIZABLE)

    def _logical_mouse_position(self, position: tuple[int, int]) -> tuple[int, int]:
        width, height = self.screen.get_size()
        scale = min(width / SCREEN_SIZE[0], height / SCREEN_SIZE[1])
        scaled_width = round(SCREEN_SIZE[0] * scale)
        scaled_height = round(SCREEN_SIZE[1] * scale)
        offset_x = (width - scaled_width) // 2
        offset_y = (height - scaled_height) // 2
        return (
            round((position[0] - offset_x) / scale),
            round((position[1] - offset_y) / scale),
        )

    def _present_scaled(self) -> None:
        width, height = self.screen.get_size()
        scale = min(width / SCREEN_SIZE[0], height / SCREEN_SIZE[1])
        scaled_size = (round(SCREEN_SIZE[0] * scale), round(SCREEN_SIZE[1] * scale))
        scaled_surface = pygame.transform.smoothscale(self.logical_surface, scaled_size)
        self.screen.fill((0, 0, 0))
        self.screen.blit(
            scaled_surface,
            ((width - scaled_size[0]) // 2, (height - scaled_size[1]) // 2),
        )
