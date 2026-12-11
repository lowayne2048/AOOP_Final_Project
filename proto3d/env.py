"""T1-0: settings for Panda3D, made before its first window opens.

Under WSLg, Mesa picks llvmpipe (software) unless told to use the GPU
through Direct3D 12 (``GALLIUM_DRIVER=d3d12``; found 2026-12-12: D3D12
(Intel Iris Xe Graphics) instead of llvmpipe). Elsewhere nothing is forced.
"""

from __future__ import annotations

import os
from pathlib import Path

# The GPU device WSL2 gives Linux (only there).
WSL_GPU = Path("/dev/dxg")


def configure(
    title: str = "T1 Panda3D", size: tuple[int, int] = (1280, 720), offscreen: bool = False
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
        "sync-video #f",  # frame times as the game draws them, not the screen's rate
        "audio-library-name null",  # no OSS device under WSLg (sound: later)
        "notify-level-device fatal",  # no /dev/input under WSLg (gamepads)
    ]
    if offscreen:
        settings.append("window-type offscreen")
    loadPrcFileData("t1-env", "\n".join(settings))
    return notes


def driver_info(base) -> dict[str, str]:
    gsg = base.win.getGsg()
    return {
        "pipe": base.pipe.getType().getName(),
        "vendor": gsg.getDriverVendor(),
        "renderer": gsg.getDriverRenderer(),
        "version": gsg.getDriverVersion(),
    }


def is_software(info: dict[str, str]) -> bool:
    renderer = info["renderer"].lower()
    return any(name in renderer for name in ("llvmpipe", "softpipe", "swrast"))
