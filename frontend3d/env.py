"""T1-0: settings for Panda3D, made before its first window opens.

Under WSLg, Mesa picks llvmpipe (software) unless told to use the GPU
through Direct3D 12 (``GALLIUM_DRIVER=d3d12``; found 2026-12-12: D3D12
(Intel Iris Xe Graphics) instead of llvmpipe). Elsewhere nothing is forced.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# The GPU device WSL2 gives Linux (only there).
WSL_GPU = Path("/dev/dxg")


def configure(
    title: str = "T1 Panda3D", size: tuple[int, int] = (1280, 720), offscreen: bool = False,
    sound: bool = False,
) -> list[str]:
    """Set the environment and Panda3D's settings; what was done, as notes."""
    notes = []
    if WSL_GPU.exists() and "GALLIUM_DRIVER" not in os.environ:
        os.environ["GALLIUM_DRIVER"] = "d3d12"
        notes.append("WSL: GALLIUM_DRIVER=d3d12")
    from panda3d.core import loadPrcFileData

    settings = [
        f"window-title {title}",
        f"win-size {size[0]} {size[1]}",
        "textures-power-2 none",  # M1c-5: the picture outline3d draws on is the window's size
        "sync-video #f",  # frame times as the game draws them, not the screen's rate
        # G5: the game's sounds through OpenAL (WSL: needs libpulse0); none
        # offscreen, in the replay and in the tests.
        "audio-library-name " + ("p3openal_audio" if sound and not offscreen else "null"),
        "notify-level-device fatal",  # no /dev/input under WSLg (gamepads)
    ]
    if offscreen:
        settings.append("window-type offscreen")
    loadPrcFileData("t1-env", "\n".join(settings))
    return notes


def load_pygame() -> None:
    """Pygame as a library only (the game's maps and rects), no window."""
    os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
    os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
    # SDL would turn Ctrl+C and SIGTERM into its own quit event, which
    # nothing reads here (Panda3D runs the loop): the process would not stop.
    os.environ.setdefault("SDL_NO_SIGNAL_HANDLERS", "1")
    import pygame

    pygame.init()


def pointer_can_be_moved() -> bool:
    """Whether a program can really put the pointer somewhere (not in WSL:
    its windows are shown by Windows, which keeps its own pointer)."""
    return not WSL_GPU.exists()


def no_input_method(window) -> bool:
    """Windows: take the input method (e.g. Bopomofo) off this window only,
    so letters come as keys whatever language is on. True if it was done."""
    if sys.platform != "win32":
        return False
    import ctypes

    associate = ctypes.windll.imm32.ImmAssociateContext
    associate.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    associate.restype = ctypes.c_void_p
    associate(window.getWindowHandle().getIntHandle(), None)
    return True


def driver_info(base) -> dict[str, str]:
    gsg = base.win.getGsg()
    return {
        "pipe": base.pipe.getType().getName(),
        "vendor": gsg.getDriverVendor(),
        "renderer": gsg.getDriverRenderer(),
        "version": gsg.getDriverVersion(),
    }
