"""sf.stock: b-roll clips and photos from Pexels and Pixabay (ADR 0007 §8, §11).

Both licenses allow use in an edited reel (a new work); unaltered files may not be resold or
redistributed. The search shows where results come from (both APIs ask for it); only files the
editor picks are downloaded, one at a time (no bulk downloads).
"""

from __future__ import annotations

import os
from typing import Any

import net
import providers
from studioflow_sdk import Context, Plugin, PluginError, capability

NAMES = {"pexels": "Pexels", "pixabay": "Pixabay"}
KEYS = {"pexels": "pexels_api_key", "pixabay": "pixabay_api_key"}
MAX_VIDEO_BYTES = 400 * 1024 * 1024
MAX_PHOTO_BYTES = 30 * 1024 * 1024


def key_of(provider: str) -> str:
    return os.environ.get(f"SF_SECRET_{KEYS[provider].upper()}", "").strip()


class StockPlugin(Plugin):
    @capability("broll.search@1")
    def search(
        self,
        ctx: Context,
        query: str,
        kind: str = "video",
        orientation: str = "",
        page: int = 1,
        per_page: int = 24,
        lang: str = "pl",
        sources: list[str] | None = None,
        day: str = "",  # part of the cache key only: results are reused for the rest of the day
    ) -> dict[str, Any]:
        """Search both services (those with a key). ``status``: provider -> ok / no_key / error text."""
        query = " ".join(query.split())[:100]
        if not query:
            raise PluginError("Wpisz, czego szukasz", code="bad_input")
        if kind not in ("video", "photo"):
            raise PluginError(f"Nieznany rodzaj: {kind}", code="bad_input")
        wanted = [s for s in (sources or list(NAMES)) if s in NAMES]
        status: dict[str, str] = {}
        found: list[list[dict[str, Any]]] = []
        for prov in wanted:
            key = key_of(prov)
            if not key:
                status[prov] = "no_key"
                continue
            ctx.progress(0.1 + 0.4 * len(status), f"Szukanie w {NAMES[prov]}: {query}")
            try:
                if prov == "pexels":
                    url = providers.pexels_url(query, kind, orientation, lang, page, per_page)
                    found.append(providers.parse_pexels(net.get_json(url, {"Authorization": key}), kind))
                else:
                    url = providers.pixabay_url(key, query, kind, orientation, lang, page, per_page)
                    found.append(providers.parse_pixabay(net.get_json(url), kind))
                status[prov] = "ok"
            except PluginError as exc:
                status[prov] = exc.message
                ctx.log(f"{NAMES[prov]}: {status[prov]}")
        if not any(v == "ok" for v in status.values()):
            if all(v == "no_key" for v in status.values()):
                raise PluginError(
                    "Brak klucza API Pexels ani Pixabay. Dodaj darmowy klucz w Ustawienia → Przebitki.",
                    code="missing_api_key",
                )
            raise PluginError("Wyszukiwanie przebitek się nie udało", code="search_failed",
                              details="; ".join(f"{NAMES[k]}: {v}" for k, v in status.items()))  # fmt: skip
        results = providers.interleave(*found)
        ctx.progress(1.0, f"Znaleziono: {len(results)}")
        return {"query": query, "kind": kind, "results": results, "status": status}

    @capability("broll.fetch@1")
    def fetch(self, ctx: Context, provider: str, id: str, kind: str, url: str) -> dict[str, Any]:
        """Downloads the picked file (clip or photo) from the provider's own servers."""
        if provider not in NAMES or not providers.host_allowed(provider, url):
            raise PluginError("Ten link nie prowadzi do serwisu z przebitkami", code="bad_url")
        ext = ".mp4" if kind == "video" else (os_ext(url) or ".jpg")
        dest = ctx.output_path(f"{provider}_{''.join(c for c in id if c.isalnum())[:24]}{ext}")
        ctx.progress(0.05, f"Pobieranie z {NAMES[provider]}")
        net.download(url, dest, max_bytes=MAX_VIDEO_BYTES if kind == "video" else MAX_PHOTO_BYTES)
        ctx.progress(1.0, "Pobrano")
        return {"path": str(dest), "kind": kind, "bytes": dest.stat().st_size}


def os_ext(url: str) -> str:
    from pathlib import PurePosixPath
    from urllib.parse import urlparse

    ext = PurePosixPath(urlparse(url).path).suffix.lower()
    return ext if ext in (".jpg", ".jpeg", ".png", ".webp") else ""
