"""Wires the core together (composition root)."""

from __future__ import annotations

import logging
from functools import partial

from studioflow_core.config import Config
from studioflow_core.db.session import Database
from studioflow_core.events import EventBus
from studioflow_core.jobs.engine import JobContext, JobEngine
from studioflow_core.keystore import KeyStore
from studioflow_core.plugins.host import PluginHost, find_uv
from studioflow_core.plugins.registry import Registry
from studioflow_core.plugins.router import Router
from studioflow_core.recipes import load_recipes
from studioflow_core.services import system
from studioflow_core.services.ai import AiService
from studioflow_core.services.assets import AssetService
from studioflow_core.services.effects import load_effects
from studioflow_core.services.formats import FormatService
from studioflow_core.services.radar import RadarService
from studioflow_core.services.reels import ReelService
from studioflow_core.services.settings import SettingsService
from studioflow_core.services.storage import StorageManager
from studioflow_core.services.system import ResolveStatus
from studioflow_core.tools import ToolManager

log = logging.getLogger(__name__)


class Hub:
    def __init__(self, config: Config) -> None:
        self.config = config
        config.ensure_dirs()
        self.bus = EventBus()
        self.db = Database(config.db_path)
        self.db.migrate()
        self.tools = ToolManager(config.tools_dir)
        self.registry = Registry(config.plugins_dir, *config.extra_plugin_dirs)
        self.registry.scan()
        self.router = Router(self.registry)
        self.router.preferences.update(config.provider_preferences)
        self.host = PluginHost(
            venvs_dir=config.venvs_dir,
            models_dir=config.models_dir,
            tools=self.tools.paths,
            uv=partial(find_uv, config.tools_dir),
            gpu_extras=config.gpu_extras,
        )
        self.engine = JobEngine(
            db=self.db,
            bus=self.bus,
            router=self.router,
            host=self.host,
            recipes=load_recipes(config.recipes_dir),
            artifacts_root=config.artifacts_dir,
            logs_dir=config.logs_dir,
            workers=config.max_parallel_jobs,
        )
        self.engine.register_builtin("tools.install", self._install_tools)
        self.settings = SettingsService(self.db, str(config.default_workspace()))
        self.formats = FormatService(self.db)
        self.reels = ReelService(self.db, self.engine, self.bus, self.settings, config.data_dir)
        self.assets = AssetService(self.db, self.engine, self.bus, config.data_dir)
        self.reels.assets = self.assets
        self.assets.on_market = self.reels.attach_market
        self.reels.ui_dist = config.ui_dist
        self.reels.effects = load_effects(config.effects_dir)
        self.reels.catalog_path = config.ui_dist / "motion-catalog.json"
        self.reels.prompts_dir = config.prompts_dir
        self.keys = KeyStore(memory=config.memory_secrets)
        self.host.secret = self.keys.get
        self.ai = AiService(self.db, self.engine, self.router, self.settings, self.keys, config.data_dir / "scratch")
        self.reels.ai = self.ai
        self.radar = RadarService(
            self.db, self.engine, self.bus, self.settings, self.ai, self.reels, config.data_dir, config.prompts_dir
        )
        self.storage = StorageManager(self.db, config, self.settings, self.bus, self.engine.active_count)
        system.free_space_hook = self.storage.ensure_space
        self.engine.register_builtin("storage.cleanup", self._cleanup)
        for recipe in ("reel-prepare", "reel-render", "reel-resolve", "asset-chart", "reel-suggest", "radar-scan"):
            self.engine.when_done(recipe, lambda _job: self.storage.request())
        self.resolve = ResolveStatus(self.router, self.host, self.bus, config.data_dir / "scratch" / "resolve")

    def start(self) -> None:
        self.engine.start()
        self.storage.start()
        self.radar.start()
        if self.tools.missing():
            self.engine.submit("tools.install", title="Pobieranie narzędzi (FFmpeg, yt-dlp)", params={})

    def stop(self) -> None:
        self.radar.stop()
        self.storage.stop()
        self.engine.stop()

    def _cleanup(self, ctx: JobContext, params: dict[str, object]) -> dict[str, object]:
        return self.storage.cleanup(everything=bool(params.get("everything")), progress=ctx.progress, as_job=True)

    def _install_tools(self, ctx: JobContext, params: dict[str, object]) -> dict[str, object]:
        missing = self.tools.missing()
        for i, spec in enumerate(missing):
            ctx.log(f"Pobieram {spec.name}")
            self.tools.install(spec, lambda f, m, i=i: ctx.progress((i + f) / max(1, len(missing)), m))
        return {"tools": self.tools.paths()}
