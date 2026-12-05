"""Window focus in labwc, through wlrctl (wlr-foreign-toplevel-management).

Both windows stay open fullscreen; glue raises the one to show. App ids:
- the shell sets `escapi-shell` (QGuiApplication::setDesktopFileName);
- FastCarPlay (SDL2) gets `fastcarplay` from SDL_VIDEO_WAYLAND_WMCLASS in its systemd unit.

A focus request that fails (window not up yet) is retried briefly; a newer request replaces it.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional, Sequence

log = logging.getLogger(__name__)

APP_IDS = {"carplay": "fastcarplay", "shell": "escapi-shell",
           "desktop": "labwc"}        # the nested labwc's window (its app_id, checked in a nested run)


class Compositor:
    RETRIES = 20
    RETRY_DELAY = 0.1

    def __init__(self, command: Optional[Sequence[str]] = ("wlrctl", "toplevel", "focus"),
                 app_ids: Optional[dict] = None):
        self.command = list(command) if command else None     # None: log only (sim)
        self.app_ids = app_ids or APP_IDS
        self.window: Optional[str] = None
        self._task: Optional[asyncio.Task] = None

    def focus(self, window: str) -> None:
        self.window = window
        if self.command is None:
            return
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = asyncio.get_running_loop().create_task(self._focus(window))

    async def _focus(self, window: str) -> None:
        argv = self.command + ["app_id:" + self.app_ids[window]]
        for _ in range(self.RETRIES):
            try:
                proc = await asyncio.create_subprocess_exec(
                    *argv, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
                _, err = await proc.communicate()
            except FileNotFoundError:
                log.error("%s not installed; can't switch windows", argv[0])
                return
            if proc.returncode == 0:
                return
            await asyncio.sleep(self.RETRY_DELAY)
        log.warning("focus %s failed: %s", window, err.decode(errors="replace").strip())
