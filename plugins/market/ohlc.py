"""Historical candles for a coin (ADR 0007 §5): Binance klines, CoinGecko as a fallback.

A candle is ``[open_ms, open, high, low, close, volume]`` (volume None when the source has none).
Times are UTC epoch milliseconds. The window ends at the candle that contains ``end_ms`` (the
minute the speaker talks about), so a chart of a stream ends where the stream was.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from urllib.parse import urlencode

from studioflow_sdk import PluginError

INTERVALS = {"5m": 300_000, "15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}
BINANCE = "https://data-api.binance.vision/api/v3/klines"  # Binance's public market-data host
COINGECKO = "https://api.coingecko.com/api/v3/coins/{id}/market_chart/range"
QUOTES = ("USDT", "USDC", "FDUSD")

Fetch = Callable[[str], Any]


def align(end_ms: int, interval: str) -> int:
    """Open time of the candle that contains ``end_ms``."""
    step = INTERVALS[interval]
    return end_ms - end_ms % step


def binance(fetch: Fetch, symbol: str, interval: str, end_ms: int, count: int) -> tuple[list[list[Any]], str]:
    """Klines ending at ``end_ms``; tries the common USD quotes. Raises LookupError when not listed."""
    for quote in QUOTES:
        q = urlencode({"symbol": f"{symbol.upper()}{quote}", "interval": interval, "endTime": end_ms,
                       "limit": count})  # fmt: skip
        try:
            rows = fetch(f"{BINANCE}?{q}")
        except PluginError as exc:
            if exc.code == "http_error":  # 400: no such pair
                continue
            raise
        if rows:
            return [[int(r[0]), float(r[1]), float(r[2]), float(r[3]), float(r[4]), float(r[5])] for r in rows], quote
    raise LookupError(symbol)


def binance_ath(fetch: Fetch, symbol: str, quote: str, end_ms: int, pages: int = 3) -> dict[str, Any] | None:
    """The highest daily high up to ``end_ms`` (up to ~8 years back)."""
    best: tuple[float, int] | None = None
    until = end_ms
    for _ in range(pages):
        q = urlencode({"symbol": f"{symbol.upper()}{quote}", "interval": "1d", "endTime": until, "limit": 1000})
        rows = fetch(f"{BINANCE}?{q}")
        if not rows:
            break
        for r in rows:
            if int(r[0]) <= end_ms and (best is None or float(r[2]) > best[0]):
                best = (float(r[2]), int(r[0]))
        if len(rows) < 1000:
            break
        until = int(rows[0][0]) - 1
    return {"price": best[0], "t_ms": best[1]} if best else None


def coingecko(fetch: Fetch, coin_id: str, interval: str, end_ms: int, count: int) -> list[list[Any]]:
    """Candles built from CoinGecko prices (5-min below a day, hourly up to 90 days, daily above).
    CoinGecko has no per-candle volume: volume is None."""
    step = INTERVALS[interval]
    last = align(end_ms, interval)
    first = last - step * (count - 1)
    q = urlencode({"vs_currency": "usd", "from": first // 1000, "to": end_ms // 1000 + 1})
    data = fetch(f"{COINGECKO.format(id=coin_id)}?{q}")
    prices = data.get("prices") or []
    return bucket(prices, step, first, last)


def bucket(prices: list[list[float]], step: int, first: int, last: int) -> list[list[Any]]:
    """Price points -> candles of ``step`` ms from ``first`` to ``last`` (open times)."""
    out: dict[int, list[Any]] = {}
    for t, p in prices:
        t = int(t)
        if t < first or t >= last + step:
            continue
        k = t - (t - first) % step
        c = out.get(k)
        if c is None:
            out[k] = [k, p, p, p, p, None]
        else:
            c[2], c[3], c[4] = max(c[2], p), min(c[3], p), p
    if not out:
        return []
    # A candle opens at the previous close (sparse sources have ~1 price per candle); an empty
    # bucket continues the previous close, so the chart has no holes.
    filled: list[list[Any]] = []
    for k in range(first, last + step, step):
        c = out.get(k)
        prev = filled[-1][4] if filled else None
        if c is None:
            if prev is not None:
                filled.append([k, prev, prev, prev, prev, None])
            continue
        if prev is not None:
            c[1], c[2], c[3] = prev, max(c[2], prev), min(c[3], prev)
        filled.append(c)
    return filled


def fetch_candles(fetch: Fetch, *, coin_id: str, symbol: str, interval: str, end_ms: int, count: int) -> dict[str, Any]:
    if interval not in INTERVALS:
        raise PluginError(f"Nieznany interwał: {interval}", code="bad_input")
    count = max(10, min(int(count), 500))
    try:
        candles, quote = binance(fetch, symbol, interval, end_ms, count)
        source = "binance"
        ath = binance_ath(fetch, symbol, quote, end_ms)
    except LookupError:
        if not coin_id:
            raise PluginError(f"Binance nie notuje {symbol.upper()}, a brak id CoinGecko", code="not_found") from None
        candles, quote, source, ath = coingecko(fetch, coin_id, interval, end_ms, count), "USD", "coingecko", None
    if len(candles) < 5:
        raise PluginError("Za mało notowań z tego okresu (coin młodszy niż wykres?)", code="no_data")
    return {"symbol": symbol.upper(), "quote": quote, "interval": interval, "source": source, "end_ms": end_ms,
            "candles": candles, "ath": ath}  # fmt: skip
