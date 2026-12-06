"""sf.graphics: graphics library import, crypto charts, proposals, animated graphic clips."""

from __future__ import annotations

import json
from fractions import Fraction
from pathlib import Path
from typing import Any

import chart
import images
import items as item_render
import keywords
import net
from studioflow_sdk import Context, Plugin, PluginError, capability


def _read_source(source: str) -> bytes:
    if source.startswith(("http://", "https://")):
        return net.get(source)
    p = Path(source)
    if not p.is_file():
        raise PluginError("Nie znaleziono pliku", code="not_found", details=source)
    return p.read_bytes()


class GraphicsPlugin(Plugin):
    @capability("graphics.import@1")
    def import_(self, ctx: Context, source: str, max_side: int = 2048) -> dict[str, Any]:
        ctx.progress(0.1, "Pobieranie grafiki")
        im = images.load_rgba(_read_source(source), max_side=max_side)
        ctx.progress(0.7, "Zapisywanie")
        main = images.save_png(im, ctx.output_path("main.png"))
        thumb = images.thumbnail(im, ctx.output_path("thumb.png"))
        return {"files": {"main": str(main), "thumb": str(thumb)}, "width": im.width, "height": im.height}

    @capability("chart.crypto@1")
    def crypto_chart(
        self,
        ctx: Context,
        coin_id: str,
        name: str,
        symbol: str,
        days: str = "30",
        vs: str = "usd",
        language: str = "pl",
        theme: dict[str, Any] | None = None,
        as_of: str = "",  # part of the cache key: market data changes over time
    ) -> dict[str, Any]:
        ctx.progress(0.1, "Pobieranie notowań (CoinGecko)")
        prices = chart.fetch_prices(coin_id, str(days), vs)
        ctx.progress(0.5, "Rysowanie wykresu")
        base, reveal, meta = chart.render(prices, name=name, symbol=symbol, days=str(days), lang=language, theme=theme)
        preview = base.copy()
        preview.alpha_composite(reveal)
        files = {
            "base": str(images.save_png(base, ctx.output_path("base.png"))),
            "reveal": str(images.save_png(reveal, ctx.output_path("reveal.png"))),
            "thumb": str(images.thumbnail(preview, ctx.output_path("thumb.png"))),
            "main": str(images.save_png(preview, ctx.output_path("preview.png"))),
        }
        data = ctx.output_path("prices.json")
        data.write_text(json.dumps({"coin": coin_id, "vs": vs, "days": days, "prices": prices}), encoding="utf-8")
        return {"files": files, "width": base.width, "height": base.height, "meta": meta, "data": str(data)}

    @capability("graphics.suggest@1")
    def suggest(
        self,
        ctx: Context,
        transcript_path: str,
        shift_ms: int = 0,
        length_ms: int | None = None,
        topics: bool = True,
        as_of: str = "",
    ) -> dict[str, Any]:
        words = json.loads(Path(transcript_path).read_text(encoding="utf-8")).get("words", [])
        # Transcript times are relative to the transcribed range; move them to the reel's range.
        words = [{**w, "start_ms": w["start_ms"] - shift_ms} for w in words]
        words = [w for w in words if w["start_ms"] >= 0 and (length_ms is None or w["start_ms"] < length_ms)]
        ctx.progress(0.1, "Lista coinów (CoinGecko)")
        market = net.get_json(
            "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=150&page=1"
        )
        coins = [keywords.Coin(c["id"], c["symbol"], c["name"], c.get("image") or "") for c in market]
        proposals = keywords.propose(words, coins, with_topics=topics)
        out = []
        for i, p in enumerate(proposals):
            ctx.check_cancelled()
            ctx.progress(0.3 + 0.7 * i / max(1, len(proposals)), f"Grafika: {p['label']}")
            try:
                im = images.load_rgba(net.get(p["url"]), max_side=1024)
            except PluginError as exc:
                ctx.log(f"Pominięto {p['label']}: {exc.message}", level="warning")
                continue
            stem = p["key"].replace(":", "_")
            out.append(
                {
                    **p,
                    "files": {
                        "main": str(images.save_png(im, ctx.output_path(f"{stem}.png"))),
                        "thumb": str(images.thumbnail(im, ctx.output_path(f"{stem}_thumb.png"))),
                    },
                    "width": im.width,
                    "height": im.height,
                    "license": "Apache-2.0 (Noto Emoji)" if p["kind"] == "icon" else "logo projektu (znak towarowy)",
                }
            )
        return {"proposals": out}

    @capability("graphics.render_items@1")
    def render_items(
        self, ctx: Context, items: list[dict[str, Any]], fps: dict[str, int], out_w: int, out_h: int
    ) -> dict[str, Any]:
        rate = Fraction(int(fps["num"]), int(fps["den"]))
        clips = []
        for i, item in enumerate(items):
            ctx.check_cancelled()
            ctx.progress(i / max(1, len(items)), f"Animacja grafiki {i + 1}/{len(items)}")
            dest = ctx.output_path(f"g{i:02d}_{item['id'][:8]}.mov")
            clips.append(item_render.render_item(ctx, ctx.tool("ffmpeg"), item, rate, int(out_w), int(out_h), dest))
        return {"clips": clips}
