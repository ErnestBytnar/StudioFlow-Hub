"""sf.graphics: graphics library import, crypto charts, graphics plan for reels (rendering: sf.motion)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import chart
import director
import images
import keywords
import net
import sentiment
from studioflow_sdk import Context, Plugin, PluginError, capability
from variety import Chooser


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

    @capability("graphics.suggest@2")
    def suggest(
        self,
        ctx: Context,
        transcript_path: str,
        shift_ms: int = 0,
        length_ms: int | None = None,
        layout: dict[str, Any] | None = None,
        stamps: bool = True,
        as_of: str = "",
        camera: bool = True,
        recipe: dict[str, Any] | None = None,
        seed: str = "",
        temperature: float = 0.0,
        recent: list[dict[str, Any]] | None = None,
        ranges: list[list[int]] | None = None,
        max_still_ms: int = 3000,
        recorded_on: str = "",
        seams: list[int] | None = None,
    ) -> dict[str, Any]:
        """Graphics plan for the reel (templates, times, places) plus coin logos for the library.
        ``recipe``: an effects recipe (effects/*.yaml); ``seed`` and ``temperature``: variants
        (0 = the house style); ``recent``: fingerprints of the client's recent reels;
        ``ranges``: plan only these parts of the reel (filling still stretches);
        ``recorded_on``: the recording day (UTC ISO date) for day-bound data (Fear & Greed);
        ``seams``: the cuts of the rough cut in reel ms (transitions, if the recipe has them)."""
        words = json.loads(Path(transcript_path).read_text(encoding="utf-8")).get("words", [])
        # Transcript times are relative to the transcribed range; move them to the reel's range.
        words = [{**w, "start_ms": w["start_ms"] - shift_ms, "end_ms": w["end_ms"] - shift_ms} for w in words]
        words = [w for w in words if w["start_ms"] >= 0 and (length_ms is None or w["start_ms"] < length_ms)]
        ctx.progress(0.1, "Lista coinów (CoinGecko)")
        market = net.get_json(
            "https://api.coingecko.com/api/v3/coins/markets?vs_currency=usd&order=market_cap_desc&per_page=150&page=1"
        )
        coins = [keywords.Coin(c["id"], c["symbol"], c["name"], c.get("image") or "") for c in market]
        style = director.style_of(recipe)
        chooser = Chooser(seed, temperature)
        fng: tuple[int, str] | None = None
        day = recorded_on or as_of
        if day and "fear_greed" in style.templates and director.sentiment_talk(words):
            try:
                if (value := sentiment.fear_greed(net.get_json, day)) is not None:
                    y, m, d = day.split("-")
                    fng = (value, f"{int(d)}.{int(m)}.{y}")
            except PluginError as exc:
                ctx.log(f"Brak indeksu Fear & Greed: {exc.message}", level="warning")
        spans = [(int(a), int(b)) for a, b in ranges] if ranges else [None]
        items = [
            it
            for rng in spans
            for it in director.plan(
                words, coins, layout or {}, length_ms, stamps=stamps, style=style, chooser=chooser, recent=recent,
                range_ms=rng, fear_greed=fng,
            )
        ]  # fmt: skip
        logos: dict[str, dict[str, Any]] = {}
        wanted = [
            (i, c) for i, it in enumerate(items) for c in [it.get("coin"), *it.get("logo_coins", {}).values()] if c
        ]
        for i, coin in wanted:
            ctx.check_cancelled()
            if coin["id"] in logos or not coin["image"]:
                continue
            ctx.progress(0.3 + 0.7 * i / max(1, len(items)), f"Logo: {coin['name']}")
            try:
                im = images.load_rgba(net.get(coin["image"]), max_side=512)
            except PluginError as exc:
                ctx.log(f"Brak logo {coin['name']}: {exc.message}", level="warning")
                continue
            stem = f"coin_{coin['id']}"
            logos[coin["id"]] = {
                "key": f"coin:{coin['id']}",
                "label": coin["name"],
                "symbol": coin["symbol"],
                "url": coin["image"],
                "files": {
                    "main": str(images.save_png(im, ctx.output_path(f"{stem}.png"))),
                    "thumb": str(images.thumbnail(im, ctx.output_path(f"{stem}_thumb.png"))),
                },
                "width": im.width,
                "height": im.height,
                "license": "logo projektu (znak towarowy)",
            }
        moves: list[dict[str, Any]] = []
        for rng in spans if camera else []:
            mine = director.camera_plan(words, items, length_ms, style=style, chooser=chooser, layout=layout,
                                        range_ms=rng)  # fmt: skip
            if rng is not None:
                busy = [t for it in items for t in (it["start_ms"], it["end_ms"])]
                busy += [t for m in mine for t in (m["start_ms"], m["end_ms"])]
                mine += director.fill_gap(words, rng, max_still_ms, busy, style=style)
            moves += mine
        effects = [x for rng in spans for x in director.fx_plan(seams or [], items, length_ms, style=style,
                                                                 chooser=chooser, range_ms=rng)]  # fmt: skip
        return {"items": items, "logos": logos, "camera": moves, "fx": effects,
                "fingerprint": director.fingerprint(items, moves, style)}  # fmt: skip
