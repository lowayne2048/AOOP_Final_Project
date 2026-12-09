from enum import Enum, auto

import pygame

from game_session import Attempt, CharacterSession, FailureReason
from map_data import SCREEN_SIZE
from urgency import UrgencySystem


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
        self.title_font = pygame.font.Font(None, 64)
        self.button_font = pygame.font.Font(None, 34)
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

    def draw(self, surface: pygame.Surface) -> None:
        overlay = pygame.Surface(SCREEN_SIZE, pygame.SRCALPHA)
        overlay.fill((12, 16, 22, 185))
        surface.blit(overlay, (0, 0))

        panel = pygame.Rect(420, 230, 440, 410)
        pygame.draw.rect(surface, (35, 40, 49), panel, border_radius=14)
        pygame.draw.rect(surface, (215, 220, 228), panel, 2, border_radius=14)
        title = self.title_font.render("PAUSED", True, (255, 255, 255))
        surface.blit(title, title.get_rect(center=(panel.centerx, 305)))

        labels = {
            PauseMenuAction.RESUME: ("Resume", (69, 125, 174)),
            PauseMenuAction.RESTART: ("Restart", (151, 77, 77)),
        }
        for action, rect in self.buttons.items():
            label, color = labels[action]
            pygame.draw.rect(surface, color, rect, border_radius=8)
            pygame.draw.rect(surface, (235, 238, 242), rect, 2, border_radius=8)
            text = self.button_font.render(label, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=rect.center))
        hint = self.button_font.render("Esc: Resume", True, (210, 218, 228))
        surface.blit(hint, hint.get_rect(center=(panel.centerx, 545)))

    def draw_give_up_confirmation(self, surface: pygame.Surface) -> None:
        overlay = pygame.Surface(SCREEN_SIZE, pygame.SRCALPHA)
        overlay.fill((12, 16, 22, 210))
        surface.blit(overlay, (0, 0))

        panel = pygame.Rect(340, 250, 600, 260)
        pygame.draw.rect(surface, (35, 40, 49), panel, border_radius=14)
        pygame.draw.rect(surface, (215, 220, 228), panel, 2, border_radius=14)
        title_font = pygame.font.Font(None, 42)
        body_font = pygame.font.Font(None, 28)
        button_font = pygame.font.Font(None, 30)
        title = title_font.render("GIVE UP THIS ATTEMPT?", True, (255, 255, 255))
        detail = body_font.render(
            "This will count as one failure.",
            True,
            (220, 224, 230),
        )
        surface.blit(title, title.get_rect(center=(panel.centerx, 305)))
        surface.blit(detail, detail.get_rect(center=(panel.centerx, 350)))

        labels = {
            GiveUpAction.CANCEL: ("Cancel", (86, 96, 110)),
            GiveUpAction.GIVE_UP: ("Give Up", (151, 77, 77)),
        }
        for action, rect in self.give_up_buttons.items():
            label, color = labels[action]
            pygame.draw.rect(surface, color, rect, border_radius=8)
            pygame.draw.rect(surface, (235, 238, 242), rect, 2, border_radius=8)
            text = button_font.render(label, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=rect.center))

    def give_up_action_at(self, position: tuple[int, int]) -> GiveUpAction | None:
        for action, rect in self.give_up_buttons.items():
            if rect.collidepoint(position):
                return action
        return None


class GameOverPanel:
    PANEL_RECT = pygame.Rect(275, 60, 730, 600)

    def __init__(self) -> None:
        self.title_font = pygame.font.Font(None, 64)
        self.body_font = pygame.font.Font(None, 34)
        self.detail_font = pygame.font.Font(None, 27)
        self.button_font = pygame.font.Font(None, 34)
        self.countdown_font = pygame.font.Font(None, 27)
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

    def draw(
        self,
        surface: pygame.Surface,
        character: CharacterSession,
        reason: FailureReason,
        remaining: float,
        duration: float,
    ) -> None:
        overlay = pygame.Surface(SCREEN_SIZE, pygame.SRCALPHA)
        overlay.fill((12, 16, 22, 190))
        surface.blit(overlay, (0, 0))

        panel = self.PANEL_RECT
        pygame.draw.rect(surface, (35, 43, 55), panel, border_radius=16)
        pygame.draw.rect(surface, (204, 216, 230), panel, 2, border_radius=16)

        title = self.title_font.render("GAME OVER", True, (255, 255, 255))
        failure_text = (
            "You couldn't hold it!"
            if reason is FailureReason.URGENCY
            else "You gave up this attempt."
        )
        detail = self.body_font.render(failure_text, True, (220, 224, 230))
        gender_label = "Male" if character.gender == "male" else "Female"
        identity = self.detail_font.render(
            f"{gender_label} Character · Class {character.class_number}",
            True,
            (220, 224, 230),
        )
        failures = self.body_font.render(
            f"Failures: {character.failures}",
            True,
            (245, 205, 137),
        )
        surface.blit(title, title.get_rect(center=(panel.centerx, 125)))
        surface.blit(detail, detail.get_rect(center=(panel.centerx, 190)))
        surface.blit(identity, identity.get_rect(center=(panel.centerx, 245)))
        surface.blit(failures, failures.get_rect(center=(panel.centerx, 280)))

        labels = {
            GameOverAction.RETRY: ("Retry Now", (69, 125, 174)),
            GameOverAction.CHANGE_CHARACTER: ("Change Character", (86, 96, 110)),
        }
        for action, rect in self.buttons.items():
            label, color = labels[action]
            pygame.draw.rect(surface, color, rect, border_radius=9)
            pygame.draw.rect(surface, (235, 238, 242), rect, 2, border_radius=9)
            text = self.button_font.render(label, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=rect.center))

        retry_hint = self.detail_font.render(
            "R — Restart Immediately",
            True,
            (205, 214, 225),
        )
        change_hint = self.detail_font.render(
            "Esc — Back to Start",
            True,
            (205, 214, 225),
        )
        surface.blit(retry_hint, retry_hint.get_rect(center=(panel.centerx, 398)))
        surface.blit(change_hint, change_hint.get_rect(center=(panel.centerx, 508)))

        seconds = max(0.0, min(max(0.0, duration), remaining))
        countdown = self.countdown_font.render(
            f"Automatically retrying in {seconds:.1f}s",
            True,
            (222, 230, 238),
        )
        surface.blit(countdown, countdown.get_rect(center=(panel.centerx, 555)))
        pygame.draw.rect(surface, (65, 77, 92), self.countdown_bar, border_radius=6)
        fill_width = (
            round(self.countdown_bar.width * seconds / duration)
            if duration > 0
            else 0
        )
        if fill_width:
            fill_rect = pygame.Rect(
                self.countdown_bar.x,
                self.countdown_bar.y,
                fill_width,
                self.countdown_bar.height,
            )
            pygame.draw.rect(surface, (160, 194, 222), fill_rect, border_radius=6)


class SuccessPanel(GameOverPanel):
    """Result panel for a successful attempt.

    Shares the Game Over layout and buttons (Retry / Change Character), but
    shows the attempt's record and has no auto-retry countdown.
    """

    def draw(  # type: ignore[override]
        self,
        surface: pygame.Surface,
        character: CharacterSession,
        attempt: Attempt,
    ) -> None:
        overlay = pygame.Surface(SCREEN_SIZE, pygame.SRCALPHA)
        overlay.fill((12, 22, 16, 190))
        surface.blit(overlay, (0, 0))

        panel = self.PANEL_RECT
        pygame.draw.rect(surface, (34, 56, 44), panel, border_radius=16)
        pygame.draw.rect(surface, (196, 230, 205), panel, 2, border_radius=16)

        title = self.title_font.render("SUCCESS!", True, (255, 255, 255))
        detail = self.body_font.render("You made it in time!", True, (220, 236, 224))
        final_urgency = attempt.final_urgency or 0.0
        record = self.detail_font.render(
            f"Time {attempt.elapsed_s:.1f}s  ·  Urgency {final_urgency:.0f}%",
            True,
            (220, 236, 224),
        )
        tally = self.body_font.render(
            f"Successes: {character.successes}   Failures: {character.failures}",
            True,
            (245, 225, 150),
        )
        surface.blit(title, title.get_rect(center=(panel.centerx, 125)))
        surface.blit(detail, detail.get_rect(center=(panel.centerx, 190)))
        surface.blit(record, record.get_rect(center=(panel.centerx, 245)))
        surface.blit(tally, tally.get_rect(center=(panel.centerx, 280)))

        labels = {
            GameOverAction.RETRY: ("Play Again", (60, 140, 96)),
            GameOverAction.CHANGE_CHARACTER: ("Change Character", (86, 96, 110)),
        }
        for action, rect in self.buttons.items():
            label, color = labels[action]
            pygame.draw.rect(surface, color, rect, border_radius=9)
            pygame.draw.rect(surface, (235, 238, 242), rect, 2, border_radius=9)
            text = self.button_font.render(label, True, (255, 255, 255))
            surface.blit(text, text.get_rect(center=rect.center))

        hints = (
            ("R — Play Again", 398),
            ("Esc — Back to Start", 508),
        )
        for text, y in hints:
            hint = self.detail_font.render(text, True, (205, 225, 212))
            surface.blit(hint, hint.get_rect(center=(panel.centerx, y)))


class UrgencyHUD:
    BAR_RECT = pygame.Rect(28, 24, 300, 24)

    def __init__(self) -> None:
        self.font = pygame.font.Font(None, 26)
        self.warning_font = pygame.font.Font(None, 30)

    def draw(self, surface: pygame.Surface, urgency: UrgencySystem) -> None:
        rect = self.BAR_RECT
        base_width = round(rect.width * min(urgency.base_urgency, 100.0) / 100)
        temporary_width = round(
            rect.width
            * min(urgency.temporary_urgency, max(0.0, 100.0 - urgency.base_urgency))
            / 100
        )
        pygame.draw.rect(surface, (45, 50, 58), rect, border_radius=5)
        if base_width:
            pygame.draw.rect(
                surface,
                (55, 125, 205),
                (rect.x, rect.y, base_width, rect.height),
            )
        if temporary_width:
            pygame.draw.rect(
                surface,
                (235, 135, 45),
                (rect.x + base_width, rect.y, temporary_width, rect.height),
            )
        pygame.draw.rect(surface, (30, 35, 40), rect, 2, border_radius=5)

        label = self.font.render(
            f"Urgency: {urgency.total_urgency:.0f}%",
            True,
            (30, 35, 40),
        )
        surface.blit(label, (rect.right + 14, rect.y + 2))
        if urgency.total_urgency >= 80:
            warning = self.warning_font.render("WARNING!", True, (190, 35, 35))
            surface.blit(warning, (rect.x, rect.bottom + 5))

    def draw_floor(self, surface: pygame.Surface, label: str) -> None:
        """The floor the player is on, at the top right (07A-1)."""
        text = self.warning_font.render(f"Floor {label}", True, (30, 35, 40))
        rect = text.get_rect(topright=(SCREEN_SIZE[0] - 28, self.BAR_RECT.y))
        box = rect.inflate(16, 8)
        pygame.draw.rect(surface, (245, 245, 235), box, border_radius=6)
        pygame.draw.rect(surface, (65, 68, 74), box, 2, border_radius=6)
        surface.blit(text, rect)

    def draw_overlay(
        self,
        surface: pygame.Surface,
        title: str,
        message: str,
        instruction: str,
    ) -> None:
        overlay = pygame.Surface(SCREEN_SIZE, pygame.SRCALPHA)
        overlay.fill((12, 16, 22, 185))
        surface.blit(overlay, (0, 0))

        title_font = pygame.font.Font(None, 72)
        body_font = pygame.font.Font(None, 34)
        center_x = SCREEN_SIZE[0] // 2
        title_text = title_font.render(title, True, (255, 255, 255))
        message_text = body_font.render(message, True, (238, 238, 238))
        instruction_text = body_font.render(instruction, True, (238, 211, 140))
        surface.blit(title_text, title_text.get_rect(center=(center_x, 290)))
        surface.blit(message_text, message_text.get_rect(center=(center_x, 355)))
        surface.blit(instruction_text, instruction_text.get_rect(center=(center_x, 420)))
