"""Disk space manager: cache size limit, LRU cleanup, usage breakdown.

Only the artifact cache is ever cleaned (everything there can be recomputed). Never touched:
originals, the graphics library, finished reels in the workspace, files used by existing
reels (downloaded VOD fragment, preview frame, transcript) and files of running jobs.
"""

from __future__ import annotations

import logging
import os
import shutil
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select

from studioflow_core.config import Config
from studioflow_core.db.models import Artifact, Reel
from studioflow_core.db.session import Database
from studioflow_core.events import EventBus
from studioflow_core.schemas import StorageArea, StorageOut
from studioflow_core.services.settings import SettingsService
from studioflow_core.services.system import disk_info

log = logging.getLogger(__name__)

GB = 1024**3
MAX_AGE_DAYS = 30  # unused cache older than this goes even below the limit
MIN_AGE_IDLE_S = 3600  # never delete something used in the last hour
MIN_AGE_BUSY_S = 24 * 3600  # ... or in the last day while jobs are running
PERIOD_S = 3 * 3600


@dataclass
class Entry:
    key: str
    path: Path
    size: int
    last_used: float  # epoch seconds


def dir_size(path: Path) -> tuple[int, float]:
    """(bytes, newest mtime) of everything under ``path``."""
    total, newest = 0, 0.0
    for root, _dirs, files in os.walk(path):
        try:
            newest = max(newest, os.stat(root).st_mtime)
        except OSError:
            continue
        for f in files:
            try:
                st = os.stat(os.path.join(root, f))
            except OSError:
                continue
            total += st.st_size
            newest = max(newest, st.st_mtime)
    return total, newest


class StorageManager:
    def __init__(
        self,
        db: Database,
        config: Config,
        settings: SettingsService,
        bus: EventBus,
        active_jobs: Callable[[], int],
    ) -> None:
        self.db, self.config, self.settings, self.bus = db, config, settings, bus
        self.active_jobs = active_jobs
        self.root = config.artifacts_dir
        self.last: dict[str, Any] | None = None
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._stop = False

    # -- background loop -------------------------------------------------------------
    def start(self) -> None:
        threading.Thread(target=self._loop, name="storage", daemon=True).start()

    def stop(self) -> None:
        self._stop = True
        self._wake.set()

    def request(self) -> None:
        """Ask for a cleanup pass soon (e.g. after a render produced new cache files)."""
        self._wake.set()

    def _loop(self) -> None:
        time.sleep(60)  # let the app start first
        while not self._stop:
            try:
                self.cleanup()
            except Exception:
                log.exception("cache cleanup failed")
            self._wake.wait(timeout=PERIOD_S)
            self._wake.clear()

    # -- scanning ------------------------------------------------------------------------
    def protected_dirs(self) -> set[Path]:
        """Cache folders holding files that existing reels still use."""
        root = self.root.resolve()
        out: set[Path] = set()
        with self.db.session() as s:
            for media in s.scalars(select(Reel.media)):
                for k in ("source_path", "frame_path", "transcript_path"):
                    p = (media or {}).get(k)
                    if not p:
                        continue
                    try:
                        rel = Path(p).resolve().relative_to(root)
                    except ValueError:
                        continue  # outside the cache (e.g. an original file)
                    if len(rel.parts) >= 2:
                        out.add(root / rel.parts[0] / rel.parts[1])
        return out

    def entries(self) -> list[Entry]:
        used: dict[str, float] = {}
        with self.db.session() as s:
            for key, created, last in s.execute(select(Artifact.key, Artifact.created_at, Artifact.last_used_at)):
                stamp = last or created
                if stamp is not None:
                    used[key] = stamp.timestamp()
        out: list[Entry] = []
        if not self.root.is_dir():
            return out
        for shard in self.root.iterdir():
            if not shard.is_dir():
                continue
            for d in shard.iterdir():
                if d.is_dir():
                    size, newest = dir_size(d)
                    out.append(Entry(d.name, d.resolve(), size, max(newest, used.get(d.name, 0.0))))
        return out

    # -- cleanup -------------------------------------------------------------------------
    def cleanup(
        self,
        *,
        everything: bool = False,
        progress: Callable[[float, str], None] | None = None,
        as_job: bool = False,
    ) -> dict[str, Any]:
        """``as_job``: running inside the cleanup job, which must not count as other work in progress."""
        with self._lock:
            limit = self.settings.get().cache_limit_gb * GB
            level = disk_info(self.config.data_dir).level
            target = 0 if everything or level == "critical" else limit / 2 if level == "warn" else limit
            busy = self.active_jobs() > (1 if as_job else 0)
            if everything:  # explicit request: only files of running jobs need protection
                min_age = MIN_AGE_IDLE_S if busy else 0
            else:
                min_age = MIN_AGE_BUSY_S if busy else MIN_AGE_IDLE_S
            now = time.time()
            protected = self.protected_dirs()
            entries = self.entries()
            removable = [e for e in entries if e.path not in protected and now - e.last_used > min_age]
            total = sum(e.size for e in entries if e.path not in protected)
            removable.sort(key=lambda e: e.last_used)  # least recently used first
            freed, removed = 0, 0
            for i, e in enumerate(removable):
                too_old = now - e.last_used > MAX_AGE_DAYS * 86400
                if total - freed <= target and not too_old:
                    continue
                if progress:
                    progress(i / max(1, len(removable)), "Usuwanie starych plików pośrednich")
                shutil.rmtree(e.path, ignore_errors=True)
                if e.path.exists():
                    continue  # locked (e.g. open in Resolve or a player): try next time
                with self.db.session() as s:
                    art = s.get(Artifact, e.key)
                    if art is not None:
                        s.delete(art)
                freed += e.size
                removed += 1
            self._clean_extras(now)
            self.last = {
                "at": datetime.now(UTC).isoformat(timespec="seconds"),
                "freed_gb": round(freed / GB, 2),
                "removed": removed,
                "cache_gb": round((total - freed) / GB, 2),
                "disk": level,
            }
        if removed:
            log.info("cache cleanup: removed %d entries, freed %.2f GB", removed, freed / GB)
        self.bus.publish("storage.cleaned", self.last)
        return self.last

    def _clean_extras(self, now: float) -> None:
        """Leftover uploads (> 1 day) and job logs (> 60 days)."""
        for folder, max_age in ((self.config.data_dir / "incoming", 86400), (self.config.logs_dir, 60 * 86400)):
            if not folder.is_dir():
                continue
            for f in folder.iterdir():
                try:
                    if f.is_file() and now - f.stat().st_mtime > max_age:
                        f.unlink()
                except OSError:
                    pass

    def ensure_space(self) -> None:
        """Called before big writes: if the disk is critical, free cache first."""
        if disk_info(self.config.data_dir).level == "critical":
            self.cleanup()

    # -- report --------------------------------------------------------------------------
    def report(self) -> StorageOut:
        protected = self.protected_dirs()
        entries = self.entries()
        cache = [e for e in entries if e.path not in protected]
        prot = [e for e in entries if e.path in protected]
        d = self.config.data_dir

        def area(key: str, path: Path) -> StorageArea:
            size = dir_size(path)[0] if path.is_dir() else 0
            return StorageArea(key=key, gb=round(size / GB, 2))  # type: ignore[arg-type]

        return StorageOut(
            data_dir=str(d),
            limit_gb=self.settings.get().cache_limit_gb,
            areas=[
                StorageArea(key="cache", gb=round(sum(e.size for e in cache) / GB, 2), entries=len(cache)),
                StorageArea(key="protected", gb=round(sum(e.size for e in prot) / GB, 2), entries=len(prot)),
                area("library", d / "library"),
                area("environments", self.config.venvs_dir),
                area("models", self.config.models_dir),
                area("tools", self.config.tools_dir),
                area("logs", self.config.logs_dir),
            ],
            disk=disk_info(d),
            last_cleanup=self.last,
        )
