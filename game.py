import pygame

from debug_tools import FRAME_S, DebugTools
from map_data import SCREEN_SIZE
from map_renderer import MapRenderer
from scenarios import Scenario
from scenes import SceneManager


class Game:
    def __init__(
        self,
        *,
        debug_stalls: bool = False,
        debug: bool = False,
        seed: int | None = None,
        speed: int = 1,
        scenario: Scenario | None = None,
    ) -> None:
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
        )
        # 07T-2a: developer tools, only when asked for.
        self.debug = DebugTools(seed=seed, speed=speed) if debug else None
        if scenario is not None:
            # Straight into it, urgency frozen (key 6 turns it back on).
            self.scene_manager.urgency_frozen = True
            if self.debug is not None:
                self.debug.freeze_urgency = True
            self.scene_manager.start_game(scenario.gender)
        self.running = True

    def run(self) -> None:
        while self.running:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.running = False
                elif event.type == pygame.VIDEORESIZE:
                    self.screen = pygame.display.set_mode(event.size, pygame.RESIZABLE)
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
