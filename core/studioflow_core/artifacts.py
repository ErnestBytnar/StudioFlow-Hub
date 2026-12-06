"""Content-addressed artifact cache: key = hash(inputs fingerprint + plugin id + version + params)."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
from typing import Any


def _fingerprint(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _fingerprint(v) for k, v in sorted(value.items())}
    if isinstance(value, list):
        return [_fingerprint(v) for v in value]
    if isinstance(value, str) and len(value) < 1024 and (":" in value or os.sep in value or "/" in value):
        try:
            p = Path(value)
            if p.is_file():
                st = p.stat()
                return {"file": str(p.resolve()), "size": st.st_size, "mtime_ns": st.st_mtime_ns}
        except (OSError, ValueError):
            pass
    return value


def cache_key(
    *, capability: str, plugin_id: str, plugin_version: str, inputs: dict[str, Any], settings: dict[str, Any]
) -> str:
    payload = {
        "capability": capability,
        "plugin": plugin_id,
        "version": plugin_version,
        "inputs": _fingerprint(inputs),
        "settings": _fingerprint(settings),
    }
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def artifact_dir(root: Path, key: str) -> Path:
    return root / key[:2] / key


def result_files_exist(result: dict[str, Any]) -> bool:
    """A cached result is valid only if every file it references still exists."""
    ok = True

    def walk(v: Any) -> None:
        nonlocal ok
        if isinstance(v, dict):
            for k, x in v.items():
                if isinstance(x, str) and (k == "path" or k.endswith("_path")) and not Path(x).exists():
                    ok = False
                walk(x)
        elif isinstance(v, list):
            for x in v:
                walk(x)

    walk(result)
    return ok
