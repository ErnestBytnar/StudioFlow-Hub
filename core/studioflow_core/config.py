"""Runtime configuration and well-known paths."""

from __future__ import annotations

import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path


def _default_data_dir() -> Path:
    base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(base) / "StudioFlow"


def _repo_root() -> Path:
    # core/studioflow_core/config.py -> repo root
    return Path(__file__).resolve().parents[2]


@dataclass
class Config:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("SF_DATA_DIR") or _default_data_dir()))
    repo_root: Path = field(default_factory=_repo_root)
    host: str = "127.0.0.1"  # never listen on other interfaces
    port: int = int(os.environ.get("SF_PORT", "8765"))
    token: str = field(default_factory=lambda: os.environ.get("SF_TOKEN") or secrets.token_urlsafe(24))
    max_parallel_jobs: int = 2
    # Dev/test switch: do not install CUDA extras into plugin venvs.
    gpu_extras: bool = os.environ.get("SF_NO_GPU_EXTRAS", "") != "1"
    extra_plugin_dirs: list[Path] = field(default_factory=list)
    provider_preferences: dict[str, str] = field(default_factory=dict)
    # Tests: keep API keys in memory instead of the Windows Credential Manager.
    memory_secrets: bool = os.environ.get("SF_MEMORY_SECRETS", "") == "1"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "studioflow.sqlite3"

    @property
    def artifacts_dir(self) -> Path:
        return self.data_dir / "artifacts"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def tools_dir(self) -> Path:
        return Path(os.environ.get("SF_TOOLS_DIR") or self.data_dir / "tools")

    @property
    def venvs_dir(self) -> Path:
        return Path(os.environ.get("SF_VENVS_DIR") or self.data_dir / "venvs")

    @property
    def models_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def plugins_dir(self) -> Path:
        return self.repo_root / "plugins"

    @property
    def recipes_dir(self) -> Path:
        return self.repo_root / "recipes"

    @property
    def effects_dir(self) -> Path:
        return self.repo_root / "effects"

    @property
    def prompts_dir(self) -> Path:
        return self.repo_root / "prompts"

    @property
    def ui_dist(self) -> Path:
        return self.repo_root / "apps" / "desktop" / "dist"

    def default_workspace(self) -> Path:
        return Path.home() / "Videos" / "StudioFlow"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.artifacts_dir, self.logs_dir, self.tools_dir, self.venvs_dir):
            d.mkdir(parents=True, exist_ok=True)
