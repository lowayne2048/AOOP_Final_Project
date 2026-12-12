"""A0: turn the view by moving the mouse, no button held.

While the game is played and its window is in front, the pointer is hidden
and put back in the middle of the window every frame; how far it had got is
how far the mouse moved. Paused (Esc), between games or in another window,
the pointer is free. Where a program may not move the pointer, this is found
out when it is first tried, and dragging works as before. WSLg has to be
told apart beforehand (``works``): it says the pointer moved when it did not,
and the view would turn faster and faster (A1, tried with a real mouse).
``toggle`` (Tab) frees the pointer with the game going on, to reach the
window's own buttons; again, or a click on the view (``take``), takes it back.
"""

from __future__ import annotations

# The pointer not going where it is put: so many frames, then give up.
PATIENCE = 30


class MouseLook:
    def __init__(self, window, works: bool = True) -> None:
        self.window = window
        self.locked = False
        self.freed = False  # by the player (Tab)
        self.works = works  # until it is seen not to
        self._proven = False  # the pointer was seen to go to the middle when put there
        self._arrived = False  # at the middle, since the last lock
        self._last: tuple[float, float] | None = None
        self._stuck = 0  # frames the pointer stayed at one place off the middle

    def toggle(self) -> None:
        self.freed = not self.freed

    def take(self) -> None:
        self.freed = False

    def hint(self) -> str:
        if not self.works:
            return "drag to look round"
        return "click or Tab: look round" if self.freed else "Tab: free the mouse"

    def _middle(self) -> tuple[int, int]:
        return self.window.getXSize() // 2, self.window.getYSize() // 2

    def _hide_pointer(self, hidden: bool) -> None:
        from panda3d.core import WindowProperties

        props = WindowProperties()
        props.setCursorHidden(hidden)
        self.window.requestProperties(props)

    def move(self, playing: bool) -> tuple[float, float] | None:
        """How far the mouse moved since the last frame (px, y down), or
        None when the pointer is free."""
        if not (playing and self.works and not self.freed and self.window.getProperties().getForeground()):
            if self.locked:
                self._release()
            return None
        x, y = self._middle()
        if not self.locked:
            self.locked = True
            self._arrived, self._stuck = False, 0
            self._hide_pointer(True)
            pointer = self.window.getPointer(0)
            self._last = (pointer.getX() - x, pointer.getY() - y)
            self.window.movePointer(0, x, y)
            return 0.0, 0.0
        pointer = self.window.getPointer(0)
        moved = (pointer.getX() - x, pointer.getY() - y)
        self._proven = self._proven or (moved == (0, 0) and self._last != (0, 0))
        self._stuck = self._stuck + 1 if moved == self._last and moved != (0, 0) else 0
        self._last = moved
        if self._stuck >= PATIENCE and not self._proven:
            self.works = False
            self._release()
            return None
        if moved != (0, 0):
            self.window.movePointer(0, x, y)
        if not self._arrived:  # still on its way: that is not the mouse moving
            self._arrived = max(abs(moved[0]), abs(moved[1])) <= self.window.getYSize() // 8
            return 0.0, 0.0
        return moved

    def _release(self) -> None:
        self.locked = False
        self._hide_pointer(False)
