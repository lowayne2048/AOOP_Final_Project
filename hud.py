"""The menus' buttons and panels: where they are on the game's 1280x720
screen and what a click there does. frontend3d.menu3d draws them (RF-2a:
the top-down drawing is gone)."""

from enum import Enum, auto

import pygame


class PauseMenuAction(Enum):
    RESUME = auto()
    RESTART = auto()


class GiveUpAction(Enum):
    CANCEL = auto()
    GIVE_UP = auto()


class GameOverAction(Enum):
    RETRY = auto()
    CHANGE_CHARACTER = auto()


class PauseMenu:
    def __init__(self) -> None:
        self.buttons = {
            PauseMenuAction.RESUME: pygame.Rect(490, 365, 300, 64),
            PauseMenuAction.RESTART: pygame.Rect(490, 445, 300, 64),
        }
        self.give_up_buttons = {
            GiveUpAction.CANCEL: pygame.Rect(405, 405, 210, 58),
            GiveUpAction.GIVE_UP: pygame.Rect(665, 405, 210, 58),
        }

    def action_at(self, position: tuple[int, int]) -> PauseMenuAction | None:
        for action, rect in self.buttons.items():
            if rect.collidepoint(position):
                return action
        return None

    def give_up_action_at(self, position: tuple[int, int]) -> GiveUpAction | None:
        for action, rect in self.give_up_buttons.items():
            if rect.collidepoint(position):
                return action
        return None


class GameOverPanel:
    PANEL_RECT = pygame.Rect(275, 60, 730, 600)

    def __init__(self) -> None:
        self.buttons = {
            GameOverAction.RETRY: pygame.Rect(440, 320, 400, 64),
            GameOverAction.CHANGE_CHARACTER: pygame.Rect(440, 430, 400, 64),
        }
        self.countdown_bar = pygame.Rect(390, 590, 500, 18)

    def action_at(self, position: tuple[int, int]) -> GameOverAction | None:
        for action, rect in self.buttons.items():
            if rect.collidepoint(position):
                return action
        return None

    def is_over_interactive_area(self, position: tuple[int, int]) -> bool:
        return any(rect.collidepoint(position) for rect in self.buttons.values())


class SuccessPanel(GameOverPanel):
    """Result panel for a successful attempt: the Game Over layout and
    buttons (Retry / Change Character), with no auto-retry countdown."""
