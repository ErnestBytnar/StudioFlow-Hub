"""Provider Router: capability -> concrete plugin, according to policy and user choice."""

from __future__ import annotations

from studioflow_core.plugins.registry import PluginInfo, Provided, Registry


class NoProviderError(LookupError):
    pass


class Router:
    def __init__(self, registry: Registry) -> None:
        self.registry = registry
        self.preferences: dict[str, str] = {}  # capability -> plugin id (from settings)
        self.policy = "local-first"  # local-first | quality-first | offline

    def resolve(self, capability: str) -> tuple[PluginInfo, Provided]:
        candidates = self.registry.providers(capability)
        if self.policy == "offline":
            candidates = [c for c in candidates if c[1].locality == "local"]
        if not candidates:
            raise NoProviderError(f"Brak wtyczki dla możliwości {capability}")
        preferred = self.preferences.get(capability)
        for plugin, prov in candidates:
            if plugin.id == preferred:
                return plugin, prov
        if self.policy == "local-first":
            candidates.sort(key=lambda c: c[1].locality != "local")
        return candidates[0]
