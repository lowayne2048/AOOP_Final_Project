"""The menus' buttons and panels: where they are on the game's 1280x720
screen and what a click there does. frontend3d.menu3d draws them (RF-2a:
the top-down drawing is gone)."""

from enum import Enum, auto

import pygame


class PauseMenuAction(Enum):
    RESUME = auto()
    SKIP_BREAK = auto()  # G1: class, and the next break
    GIVE_UP = auto()  # G1: 兜不住洗, no asking again


class PauseMenu:
    def __init__(self) -> None:
        self.buttons = {
            PauseMenuAction.RESUME: pygame.Rect(490, 285, 300, 64),
            PauseMenuAction.SKIP_BREAK: pygame.Rect(490, 365, 300, 64),
            PauseMenuAction.GIVE_UP: pygame.Rect(490, 445, 300, 64),
        }

    def action_at(self, position: tuple[int, int]) -> PauseMenuAction | None:
        for action, rect in self.buttons.items():
            if rect.collidepoint(position):
                return action
        return None


class ResultsPanel:
    """G1: how the game went, and the leaderboard's first few."""

    PANEL_RECT = pygame.Rect(275, 60, 730, 600)
    countdown_bar = pygame.Rect(390, 610, 500, 18)
