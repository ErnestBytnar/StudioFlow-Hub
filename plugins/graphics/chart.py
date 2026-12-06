"""Animated crypto price chart: market data (CoinGecko) -> two PNG layers.

``base`` (panel, header, grid) is shown at once; ``reveal`` (area + line) is drawn left
to right by the ``draw`` animation. Rendering is 2x supersampled for smooth lines.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import quote

import net
from PIL import Image, ImageChops, ImageDraw, ImageFont

W, H = 1000, 640
SS = 2  # supersampling
PAD = 40
PLOT_TOP, PLOT_BOTTOM = 175, H - 48
UP, DOWN = "#22C55E", "#EF4444"
TEXT, SUBTEXT = "#FFFFFF", "#9CA3AF"
FONT_DIR = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"

PERIODS = {
    "1": ("24 h", "24 h"),
    "7": ("7 dni", "7 days"),
    "30": ("30 dni", "30 days"),
    "90": ("90 dni", "90 days"),
    "180": ("180 dni", "180 days"),
    "365": ("1 rok", "1 year"),
    "max": ("od początku", "all time"),
}


def fetch_prices(coin_id: str, days: str, vs: str = "usd") -> list[tuple[int, float]]:
    url = (
        f"https://api.coingecko.com/api/v3/coins/{quote(coin_id)}/market_chart"
        f"?vs_currency={quote(vs)}&days={quote(str(days))}"
    )
    data = net.get_json(url)
    prices = [(int(t), float(p)) for t, p in data.get("prices", []) if p is not None]
    if len(prices) < 2:
        from studioflow_sdk import PluginError

        raise PluginError("Brak danych cenowych dla tego coina", code="no_data")
    return prices


def downsample(prices: list[tuple[int, float]], n: int = 240) -> list[tuple[int, float]]:
    if len(prices) <= n:
        return prices
    step = (len(prices) - 1) / (n - 1)
    return [prices[round(i * step)] for i in range(n)]


def fmt_price(v: float, lang: str) -> str:
    decimals = 0 if v >= 1000 else 2 if v >= 1 else 4 if v >= 0.01 else 8
    s = f"{v:,.{decimals}f}"
    if lang == "pl":
        return s.replace(",", " ").replace(".", ",") + " $"
    return "$" + s


def fmt_change(pct: float, lang: str) -> str:
    s = f"{pct:+.1f}%"
    return s.replace(".", ",") if lang == "pl" else s


def _font(names: tuple[str, ...], size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for n in names:
        p = FONT_DIR / n
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default(size)


def _rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def render(
    prices: list[tuple[int, float]],
    *,
    name: str,
    symbol: str,
    days: str,
    lang: str = "pl",
    theme: dict[str, Any] | None = None,
) -> tuple[Image.Image, Image.Image, dict[str, Any]]:
    theme = theme or {}
    pts = downsample(prices)
    first, last = pts[0][1], pts[-1][1]
    change = (last / first - 1) * 100 if first else 0.0
    line_color = theme.get("line") or (UP if change >= 0 else DOWN)
    s = SS
    base = Image.new("RGBA", (W * s, H * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    if theme.get("background", "panel") == "panel":
        d.rounded_rectangle((0, 0, W * s - 1, H * s - 1), radius=36 * s, fill=(12, 14, 20, 230))

    title_f = _font(("ariblk.ttf", "arialbd.ttf"), 46 * s)
    sub_f = _font(("arialbd.ttf", "arial.ttf"), 28 * s)
    price_f = _font(("ariblk.ttf", "arialbd.ttf"), 44 * s)
    chg_f = _font(("arialbd.ttf", "arial.ttf"), 32 * s)
    period = PERIODS.get(str(days), (f"{days} dni", f"{days} days"))[0 if lang == "pl" else 1]
    d.text((PAD * s, PAD * s), name.upper(), font=title_f, fill=TEXT)
    d.text((PAD * s, (PAD + 62) * s), f"{symbol.upper()} · {period}", font=sub_f, fill=SUBTEXT)
    d.text(((W - PAD) * s, PAD * s), fmt_price(last, lang), font=price_f, fill=TEXT, anchor="ra")
    d.text(
        ((W - PAD) * s, (PAD + 62) * s),
        fmt_change(change, lang),
        font=chg_f,
        fill=UP if change >= 0 else DOWN,
        anchor="ra",
    )
    for i in range(4):
        y = (PLOT_TOP + (PLOT_BOTTOM - PLOT_TOP) * i / 3) * s
        d.line((PAD * s, y, (W - PAD) * s, y), fill=(255, 255, 255, 28), width=s)

    lo = min(p for _, p in pts)
    hi = max(p for _, p in pts)
    span = (hi - lo) or abs(hi) or 1.0
    t0, t1 = pts[0][0], pts[-1][0]
    tspan = (t1 - t0) or 1
    top, bottom = (PLOT_TOP + 12) * s, (PLOT_BOTTOM - 6) * s
    left, right = PAD * s, (W - PAD) * s
    xy = [(left + (right - left) * (t - t0) / tspan, bottom - (bottom - top) * (p - lo) / span) for t, p in pts]

    reveal = Image.new("RGBA", (W * s, H * s), (0, 0, 0, 0))
    # Area under the line with a vertical fade.
    mask = Image.new("L", reveal.size, 0)
    ImageDraw.Draw(mask).polygon([*xy, (xy[-1][0], PLOT_BOTTOM * s), (xy[0][0], PLOT_BOTTOM * s)], fill=255)
    grad = Image.new("L", (1, reveal.size[1]), 0)
    for y in range(reveal.size[1]):
        k = (y - top) / max(1, PLOT_BOTTOM * s - top)
        grad.putpixel((0, y), max(0, min(255, round(110 * (1 - k)))))
    grad = grad.resize(reveal.size)
    fill = Image.new("RGBA", reveal.size, (*_rgb(line_color), 255))
    fill.putalpha(ImageChops.multiply(mask, grad))
    reveal.alpha_composite(fill)
    rd = ImageDraw.Draw(reveal)
    rd.line(xy, fill=line_color, width=6 * s, joint="curve")
    ex, ey = xy[-1]
    rd.ellipse((ex - 16 * s, ey - 16 * s, ex + 16 * s, ey + 16 * s), fill=(*_rgb(line_color), 70))
    rd.ellipse((ex - 9 * s, ey - 9 * s, ex + 9 * s, ey + 9 * s), fill=line_color)

    base = base.resize((W, H), Image.Resampling.LANCZOS)
    reveal = reveal.resize((W, H), Image.Resampling.LANCZOS)
    meta = {
        "first": first,
        "last": last,
        "change_pct": round(change, 2),
        "from_ms": t0,
        "to_ms": t1,
        "points": len(pts),
        "line": line_color,
    }
    return base, reveal, meta
