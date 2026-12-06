"""Plugin base class, capability decorator and the per-invocation Context."""

from __future__ import annotations

import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

_CAPABILITY_ATTR = "__sf_capability__"


class PluginError(Exception):
    """An expected, user-facing failure. ``message`` is shown in the UI (Polish)."""

    def __init__(self, message: str, *, code: str = "plugin_error", details: Any = None) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.details = details


class Cancelled(Exception):
    """Raised by :meth:`Context.check_cancelled` when the job was cancelled."""


def capability(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """Mark a plugin method as the implementation of a capability, e.g. ``transcribe@1``."""

    def mark(fn: Callable[..., Any]) -> Callable[..., Any]:
        setattr(fn, _CAPABILITY_ATTR, name)
        return fn

    return mark


class Plugin:
    """Base class for plugins. Override :meth:`warmup` for one-time setup."""

    def warmup(self, ctx: Context) -> None:
        """Called once before the first invocation."""

    @classmethod
    def capabilities(cls) -> dict[str, str]:
        """Map capability name -> method name."""
        found: dict[str, str] = {}
        for attr in dir(cls):
            fn = getattr(cls, attr, None)
            cap = getattr(fn, _CAPABILITY_ATTR, None)
            if cap:
                found[cap] = attr
        return found


class Context:
    """Everything a capability call may use. Created by the worker for each invocation."""

    def __init__(
        self,
        *,
        work_dir: Path,
        settings: dict[str, Any],
        tools: dict[str, str],
        emit: Callable[[str, dict[str, Any]], None],
        cancel_event: threading.Event,
    ) -> None:
        self.work_dir = work_dir
        self.settings = settings
        self.tools = tools
        self._emit = emit
        self._cancel = cancel_event
        self._last_fraction = -1.0

    # -- reporting -----------------------------------------------------------------
    def progress(self, fraction: float, message: str = "") -> None:
        """Report progress in [0, 1]. Throttled to meaningful changes."""
        fraction = max(0.0, min(1.0, fraction))
        if abs(fraction - self._last_fraction) < 0.005 and not message:
            return
        self._last_fraction = fraction
        self._emit("progress", {"fraction": round(fraction, 4), "message": message})

    def log(self, message: str, level: str = "info") -> None:
        self._emit("log", {"level": level, "message": message})

    # -- cancellation --------------------------------------------------------------
    @property
    def cancelled(self) -> bool:
        return self._cancel.is_set()

    def check_cancelled(self) -> None:
        if self._cancel.is_set():
            raise Cancelled()

    # -- helpers -------------------------------------------------------------------
    def tool(self, name: str) -> str:
        """Absolute path of a bundled tool (ffmpeg, ffprobe, yt-dlp, deno)."""
        path = self.tools.get(name)
        if not path:
            raise PluginError(
                f"Brak narzędzia: {name}. Uruchom ponownie StudioFlow, aby je pobrać.", code="tool_missing"
            )
        return path

    def output_path(self, name: str) -> Path:
        """A path inside this invocation's (content-addressed) output directory."""
        self.work_dir.mkdir(parents=True, exist_ok=True)
        return self.work_dir / name
