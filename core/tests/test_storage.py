import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from studioflow_core.config import Config
from studioflow_core.db.models import Artifact, Reel
from studioflow_core.db.session import Database
from studioflow_core.events import EventBus
from studioflow_core.schemas import DiskInfo
from studioflow_core.services.settings import SettingsService
from studioflow_core.services.storage import StorageManager


def _entry(root: Path, key: str, mb: float, age_s: float) -> Path:
    d = root / key[:2] / key
    d.mkdir(parents=True)
    f = d / "plik ż.bin"
    f.write_bytes(b"\0" * int(mb * 1024 * 1024))
    t = time.time() - age_s
    for p in (f, d):
        os.utime(p, (t, t))
    return f


def test_cleanup_keeps_reel_files_and_removes_lru_over_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("SF_DATA_DIR", str(tmp_path / "data ł"))
    cfg = Config()
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    db.migrate()
    settings = SettingsService(db, str(tmp_path / "ws"))
    st = settings.get()
    st.cache_limit_gb = 2.0  # schema minimum; the test entries are tiny, so lower it below
    settings.put(st)
    root = cfg.artifacts_dir
    source = _entry(root, "aa" + "1" * 62, 3, age_s=5 * 86400)  # used by a reel: protected
    old = _entry(root, "bb" + "2" * 62, 3, age_s=4 * 86400)
    newer = _entry(root, "cc" + "3" * 62, 2, age_s=2 * 86400)
    fresh = _entry(root, "dd" + "4" * 62, 2, age_s=60)  # used a minute ago: never removed
    ancient = _entry(root, "ee" + "5" * 62, 0.1, age_s=40 * 86400)  # older than 30 days
    with db.session() as s:
        s.add(Reel(id="r1", title="t", status="ready", source={}, spec={}, outputs={},
                   media={"source_path": str(source), "frame_path": str(source)}))  # fmt: skip
        s.add(Artifact(key="bb" + "2" * 62, capability="x@1", plugin_id="p", plugin_version="1", result={},
                       created_at=datetime.now(UTC) - timedelta(days=4)))  # fmt: skip

    disk = DiskInfo(path="X:\\", free_gb=500, total_gb=1000, level="ok")
    monkeypatch.setattr("studioflow_core.services.storage.disk_info", lambda _p: disk)
    mgr = StorageManager(db, cfg, settings, EventBus(), active_jobs=lambda: 0)
    monkeypatch.setattr("studioflow_core.services.storage.GB", 1024 * 1024 * 3)  # limit 2 "GB" = 6 MB
    res = mgr.cleanup()
    assert source.exists() and fresh.exists() and newer.exists()
    assert not old.exists() and not ancient.exists()
    assert res["removed"] == 2
    with db.session() as s:
        assert s.get(Artifact, "bb" + "2" * 62) is None

    everything = mgr.cleanup(everything=True)
    assert source.exists() and not fresh.exists() and not newer.exists() and everything["removed"] == 2
    report = mgr.report()
    areas = {a.key: a for a in report.areas}
    assert areas["protected"].entries == 1 and areas["cache"].entries == 0


def test_low_disk_halves_the_limit(tmp_path, monkeypatch):
    monkeypatch.setenv("SF_DATA_DIR", str(tmp_path / "d"))
    cfg = Config()
    cfg.ensure_dirs()
    db = Database(cfg.db_path)
    db.migrate()
    settings = SettingsService(db, str(tmp_path / "ws"))
    a = _entry(cfg.artifacts_dir, "aa" + "1" * 62, 2, age_s=3 * 86400)
    b = _entry(cfg.artifacts_dir, "bb" + "2" * 62, 2, age_s=2 * 86400)
    monkeypatch.setattr("studioflow_core.services.storage.GB", 1024 * 1024)  # default limit 15 "GB" = 15 MB
    low = DiskInfo(path="X:\\", free_gb=30, total_gb=1000, level="warn")
    monkeypatch.setattr("studioflow_core.services.storage.disk_info", lambda _p: low)
    mgr = StorageManager(db, cfg, settings, EventBus(), active_jobs=lambda: 1)
    assert mgr.cleanup()["removed"] == 0  # 4 MB < 7.5 MB
    crit = DiskInfo(path="X:\\", free_gb=5, total_gb=1000, level="critical")
    monkeypatch.setattr("studioflow_core.services.storage.disk_info", lambda _p: crit)
    assert mgr.cleanup()["removed"] == 2 and not a.exists() and not b.exists()
