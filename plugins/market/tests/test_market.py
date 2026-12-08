import json
from urllib.parse import parse_qs, urlparse

import ohlc
import pytest
from market_plugin import MarketPlugin, parse_end
from studioflow_sdk import PluginError
from studioflow_sdk.testing import RecordingContext, invoke

H = 3_600_000
END = parse_end("2026-12-06T19:37:00+01:00")  # the minute the speaker talks about


def kline(t, o, h, low, c, v=10.0):
    return [t, str(o), str(h), str(low), str(c), str(v), t + H - 1, "0", 1, "0", "0", "0"]


class FakeApi:
    """Binance klines for BTCUSDT only; CoinGecko prices for anything; records the calls."""

    def __init__(self):
        self.calls = []

    def __call__(self, url):
        self.calls.append(url)
        u = urlparse(url)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if "binance" in u.netloc:
            if q["symbol"] != "BTCUSDT":
                raise PluginError("400", code="http_error")
            end, limit = int(q["endTime"]), int(q["limit"])
            step = ohlc.INTERVALS[q["interval"]]
            last = ohlc.align(end, q["interval"])
            if q["interval"] == "1d":  # ATH search: one page with a peak 100 days back
                return [kline(last - i * step, 60, 109_000 if i == 100 else 90_000, 50, 70) for i in range(300)][::-1]
            return [kline(last - (limit - 1 - i) * step, 100 + i, 102 + i, 99 + i, 101 + i) for i in range(limit)]
        start = int(q["from"]) * 1000
        return {"prices": [[start + k * 300_000, 1.0 + k * 0.01] for k in range(int((int(q["to"]) * 1000 - start)
                                                                                    / 300_000))]}  # fmt: skip


def test_binance_window_ends_on_the_spoken_minute_with_ath():
    api = FakeApi()
    data = ohlc.fetch_candles(api, coin_id="bitcoin", symbol="btc", interval="1h", end_ms=END, count=48)
    c = data["candles"]
    assert (data["source"], data["quote"], len(c)) == ("binance", "USDT", 48)
    assert c[-1][0] == ohlc.align(END, "1h") and c[-1][0] <= END < c[-1][0] + H
    assert c[0][1:5] == [100.0, 102.0, 99.0, 101.0]
    assert data["ath"]["price"] == 109_000


def test_unlisted_coins_fall_back_to_coingecko_without_volume():
    api = FakeApi()
    data = ohlc.fetch_candles(api, coin_id="aster-2", symbol="aster", interval="1h", end_ms=END, count=24)
    assert data["source"] == "coingecko" and data["ath"] is None
    assert len(data["candles"]) == 24 and all(c[5] is None for c in data["candles"])
    assert [u for u in api.calls if "binance" in u][-1].count("ASTERFDUSD") == 1  # all quotes tried
    o, h, low, cl = data["candles"][0][1:5]
    assert low <= o <= h and low <= cl <= h
    with pytest.raises(PluginError):
        ohlc.fetch_candles(api, coin_id="", symbol="aster", interval="1h", end_ms=END, count=24)


def test_bucket_fills_gaps_with_the_previous_close():
    c = ohlc.bucket([[0, 1.0], [10, 3.0], [20, 2.0], [250, 5.0]], 100, 0, 300)
    assert c == [[0, 1.0, 3.0, 1.0, 2.0, None], [100, 2.0, 2.0, 2.0, 2.0, None], [200, 2.0, 5.0, 2.0, 5.0, None],
                 [300, 5.0, 5.0, 5.0, 5.0, None]]  # fmt: skip


def test_capability_writes_data_and_preview(tmp_path, monkeypatch):
    import net

    monkeypatch.setattr(net, "get_json", FakeApi())
    ctx = RecordingContext(tmp_path / "out ą")
    out = invoke(MarketPlugin(), "market.ohlc@1", ctx, symbol="BTC", coin_id="bitcoin", name="Bitcoin",
                 end="2026-12-06T19:37:00+01:00", interval="1h", count=60)  # fmt: skip
    data = json.loads(open(out["files"]["data"], encoding="utf-8").read())
    assert (data["name"], data["symbol"], len(data["candles"]), out["source"]) == ("Bitcoin", "BTC", 60, "binance")
    assert out["last_ms"] == ohlc.align(END, "1h")
    with pytest.raises(PluginError):
        invoke(MarketPlugin(), "market.ohlc@1", ctx, symbol="BTC", end="2999-01-01T00:00:00")
