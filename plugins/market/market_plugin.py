"""sf.market: market data for reel graphics (ADR 0007 §5)."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import net
import ohlc
from PIL import Image, ImageDraw
from studioflow_sdk import Context, Plugin, PluginError, capability

UP = (34, 214, 122, 255)
DOWN = (255, 77, 109, 255)


def parse_end(end: str) -> int:
    """ISO time (with zone; naive = UTC) -> epoch ms."""
    try:
        dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
    except ValueError as exc:
        raise PluginError(f"Zła data: {end}", code="bad_input") from exc
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return int(dt.timestamp() * 1000)


def thumbnail(candles: list[list[Any]], w: int = 640, h: int = 360) -> Image.Image:
    """A small candle chart for the library."""
    img = Image.new("RGBA", (w, h), (14, 17, 24, 255))
    d = ImageDraw.Draw(img)
    lo = min(c[3] for c in candles)
    hi = max(c[2] for c in candles)
    span = (hi - lo) or 1.0
    pad = 18
    cw = (w - pad * 2) / len(candles)

    def y(p: float) -> float:
        return pad + (hi - p) / span * (h - pad * 2)

    for i, (_, o, hh, ll, c, _v) in enumerate(candles):
        x = pad + i * cw + cw / 2
        col = UP if c >= o else DOWN
        d.line([(x, y(hh)), (x, y(ll))], fill=col, width=1)
        top, bot = sorted((y(o), y(c)))
        d.rectangle([x - cw * 0.35, top, x + cw * 0.35, max(bot, top + 1)], fill=col)
    return img


class MarketPlugin(Plugin):
    @capability("market.ohlc@1")
    def candles(
        self,
        ctx: Context,
        symbol: str,
        end: str,
        coin_id: str = "",
        name: str = "",
        interval: str = "1h",
        count: int = 72,
    ) -> dict[str, Any]:
        """Candles of ``symbol`` ending at ``end`` (ISO time of the recording), plus the all-time
        high up to that moment. Files: ``data`` (JSON for the chart_ta template) and a preview."""
        end_ms = parse_end(end)
        if end_ms > datetime.now(UTC).timestamp() * 1000 + 60_000:
            raise PluginError("Data wykresu jest w przyszłości", code="bad_input")
        ctx.progress(0.1, f"Notowania {symbol.upper()} ({interval})")
        data = ohlc.fetch_candles(net.get_json, coin_id=coin_id, symbol=symbol, interval=interval,
                                  end_ms=end_ms, count=count)  # fmt: skip
        data["name"] = name or symbol.upper()
        data["coin_id"] = coin_id
        ctx.progress(0.8, "Podgląd")
        path = ctx.output_path("ohlc.json")
        path.write_text(json.dumps(data), encoding="utf-8")
        img = thumbnail(data["candles"])
        main = ctx.output_path("preview.png")
        img.save(main)
        thumb = ctx.output_path("thumb.png")
        img.resize((320, 180), Image.Resampling.LANCZOS).save(thumb)
        first, last = data["candles"][0][0], data["candles"][-1][0]
        ctx.progress(1.0, "Gotowe")
        return {"files": {"main": str(main), "thumb": str(thumb), "data": str(path)}, "width": img.width,
                "height": img.height, "source": data["source"], "quote": data["quote"],
                "first_ms": first, "last_ms": last, "candles": len(data["candles"]), "ath": data["ath"]}  # fmt: skip
