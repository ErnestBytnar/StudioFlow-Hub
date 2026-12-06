"""Discover plugins from ``plugins/*/plugin.toml``. Never imports plugin code."""

from __future__ import annotations

import logging
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

SDK_MAJOR = 1


@dataclass(frozen=True)
class Provided:
    capability: str
    locality: str = "local"
    cache: bool = True
    gpu_vram_gb: float = 0.0
    cpu_fallback: bool = True
    exclusive: str | None = None  # resource lane, e.g. "gpu" or "resolve"


@dataclass(frozen=True)
class PluginInfo:
    id: str
    name: str
    version: str
    dir: Path
    entry: str
    runtime: str
    python: str
    gpu_extras: tuple[str, ...]
    provides: tuple[Provided, ...]
    settings_schema: dict[str, Any] = field(default_factory=dict)
    secrets: tuple[str, ...] = ()  # names from [secrets]; only these reach the plugin process


def _sdk_compatible(spec: str) -> bool:
    # Minimal check of ">=1.0,<2.0"-style ranges against the SDK major version.
    return f"<{SDK_MAJOR + 1}" in spec.replace(" ", "") or spec.strip() in ("", "*")


def load_plugin(manifest: Path) -> PluginInfo:
    data = tomllib.loads(manifest.read_text(encoding="utf-8"))
    p = data["plugin"]
    if not _sdk_compatible(str(p.get("sdk", ""))):
        raise ValueError(f"{manifest}: incompatible sdk range {p.get('sdk')}")
    py = data.get("runtime", {}).get("python", {})
    provides = []
    for item in data.get("provides", []):
        res = item.get("resources", {})
        provides.append(
            Provided(
                capability=item["capability"],
                locality=item.get("locality", "local"),
                cache=item.get("cache", True),
                gpu_vram_gb=float(res.get("gpu_vram_gb", 0)),
                cpu_fallback=bool(res.get("cpu_fallback", True)),
                exclusive=res.get("exclusive"),
            )
        )
    return PluginInfo(
        id=p["id"],
        name=p["name"],
        version=p["version"],
        dir=manifest.parent,
        entry=p["entry"],
        runtime=p.get("runtime", "python-isolated"),
        python=str(py.get("python", "3.12")),
        gpu_extras=tuple(py.get("gpu_extras", [])),
        provides=tuple(provides),
        settings_schema=data.get("settings", {}),
        secrets=tuple(str(n) for n in data.get("secrets", {}).get("names", [])),
    )


class Registry:
    def __init__(self, *plugins_dirs: Path) -> None:
        self.plugins_dirs = plugins_dirs
        self.plugins: dict[str, PluginInfo] = {}
        self.errors: dict[str, str] = {}

    def scan(self) -> None:
        self.plugins.clear()
        self.errors.clear()
        manifests = [m for d in self.plugins_dirs for m in sorted(d.glob("*/plugin.toml"))]
        for manifest in manifests:
            try:
                info = load_plugin(manifest)
            except Exception as exc:  # noqa: BLE001 - a broken plugin must not stop the hub
                self.errors[str(manifest.parent.name)] = f"{type(exc).__name__}: {exc}"
                log.warning("plugin %s skipped: %s", manifest, exc)
                continue
            self.plugins[info.id] = info

    def providers(self, capability: str) -> list[tuple[PluginInfo, Provided]]:
        return [(p, prov) for p in self.plugins.values() for prov in p.provides if prov.capability == capability]
