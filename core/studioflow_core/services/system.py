"""Disk space guard and Resolve status polling."""

from __future__ import annotations

import logging
import shutil
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from studioflow_core.events import EventBus
from studioflow_core.plugins.host import CancelToken, PluginCallError, PluginHost
from studioflow_core.plugins.router import NoProviderError, Router
from studioflow_core.schemas import DiskInfo

log = logging.getLogger(__name__)
WARN_GB, CRITICAL_GB = 50.0, 10.0


def disk_info(path: Path) -> DiskInfo:
    probe = path
    while not probe.exists() and probe.parent != probe:
        probe = probe.parent
    usage = shutil.disk_usage(probe)
    free = usage.free / 1024**3
    level = "critical" if free < CRITICAL_GB else "warn" if free < WARN_GB else "ok"
    return DiskInfo(
        path=str(probe.anchor or probe), free_gb=round(free, 1), total_gb=round(usage.total / 1024**3, 1), level=level
    )


class DiskFullError(Exception):
    pass


# Set by the Hub: frees cache before we give up on a nearly full disk.
free_space_hook: Callable[[], None] | None = None


def ensure_space(*paths: Path) -> None:
    if free_space_hook is not None and any(disk_info(p).level == "critical" for p in paths):
        try:
            free_space_hook()
        except Exception:
            log.exception("cleanup before write failed")
    for p in paths:
        info = disk_info(p)
        if info.level == "critical":
            raise DiskFullError(
                f"Za mało miejsca na dysku {info.path} ({info.free_gb} GB). Zwolnij miejsce "
                f"albo zmień folder roboczy w ustawieniach."
            )


class ResolveStatus:
    """Polls resolve.status@1 in the background while a UI is connected."""

    def __init__(self, router: Router, host: PluginHost, bus: EventBus, scratch: Path) -> None:
        self.router, self.host, self.bus, self.scratch = router, host, bus, scratch
        self.status: dict[str, Any] = {"connected": False, "checked": False}
        self.last_ui_seen = 0.0
        self._wake = threading.Event()
        threading.Thread(target=self._loop, name="resolve-status", daemon=True).start()

    def touch(self) -> None:
        first = self.last_ui_seen == 0.0
        self.last_ui_seen = time.monotonic()
        if first:
            self._wake.set()

    def refresh_now(self) -> None:
        self._wake.set()

    def _loop(self) -> None:
        while True:
            self._wake.wait(timeout=20)
            self._wake.clear()
            if time.monotonic() - self.last_ui_seen > 120:
                continue
            try:
                plugin, _ = self.router.resolve("resolve.status@1")
                result = self.host.invoke(
                    plugin,
                    "resolve.status@1",
                    inputs={},
                    settings={},
                    work_dir=self.scratch,
                    on_progress=lambda f, m: None,
                    on_log=lambda line: None,
                    cancel=CancelToken.new(),
                    timeout_s=60,
                )
            except (PluginCallError, NoProviderError, OSError) as exc:
                result = {"connected": False, "message": str(exc)}
            result["checked"] = True
            if result != self.status:
                self.status = result
                self.bus.publish("resolve.status", result)
