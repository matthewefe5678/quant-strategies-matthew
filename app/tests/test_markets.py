"""Offline tests for the extra markets: catalog, feed fallback and the trend signal."""
import numpy as np
import pandas as pd
import pytest

import market_signal
import markets


def test_catalog_has_every_requested_pair():
    sizes = {k: len(v) for k, v in markets.CATEGORIES.items()}
    assert sizes == {"Large caps": 9, "Layer 1": 21, "Layer 2": 13, "DeFi": 16, "Meme": 14, "AI": 6, "Gaming": 6,
                     "Synthetic indices (Deriv)": 14, "Forex": 7}
    assert len(markets.BY_ID) == 106                       # no duplicate ids
    assert markets.BY_ID["1000PEPEUSDT"].source == "crypto"
    assert markets.BY_ID["EURUSD"].symbol == "EURUSD=X"
    assert markets.BY_ID["JUMP75"].symbol == "Jump 75 Index"


def _rows(n=50, start=100.0):
    t0 = pd.Timestamp("2026-01-01").value // 10**6
    return [(t0 + i * 86_400_000, start, start * 1.01, start * 0.99, start + i) for i in range(n)]


def test_crypto_falls_back_to_next_feed(monkeypatch, tmp_path):
    monkeypatch.setattr(markets, "CACHE", tmp_path)
    calls = []

    def blocked(sym, tf="1D"):
        calls.append("bybit")
        raise RuntimeError("403 blocked")

    def ok(sym, tf="1D"):
        calls.append("binance")
        return markets._series(_rows())
    monkeypatch.setattr(markets, "CRYPTO_FEEDS", [("bybit", blocked), ("binance", ok)])
    got, err = markets.ohlc(["BTCUSDT"])
    assert calls == ["bybit", "binance"] and not err
    assert list(got["BTCUSDT"].columns) == ["open", "high", "low", "close"]
    assert got["BTCUSDT"]["close"].iloc[-1] == 149.0
    # second call is served from the cache
    got2, _ = markets.ohlc(["BTCUSDT"])
    assert calls == ["bybit", "binance"] and len(got2["BTCUSDT"]) == 50


def test_bitget_scales_1000_contracts(monkeypatch):
    seen = []

    def one(symbol, scale, tf="1D"):
        seen.append((symbol, scale))
        if symbol.startswith("1000"):
            raise RuntimeError("symbol not found")
        return markets._series(_rows(5, 0.00001), scale)
    monkeypatch.setattr(markets, "_bitget_one", one)
    df = markets._bitget("1000SHIBUSDT")
    assert seen == [("1000SHIBUSDT", 1.0), ("SHIBUSDT", 1000.0)]
    assert df["open"].iloc[0] == pytest.approx(0.01)


def test_failures_are_reported_not_raised(monkeypatch, tmp_path):
    monkeypatch.setattr(markets, "CACHE", tmp_path)
    monkeypatch.setattr(markets, "CRYPTO_FEEDS", [("x", lambda s, tf="1D": (_ for _ in ()).throw(RuntimeError("down")))])
    monkeypatch.setattr(markets, "_deriv_histories", lambda insts, tf="1D": (_ for _ in ()).throw(RuntimeError("no ws")))
    df, err = markets.histories(["BTCUSDT", "BOOM1000"])
    assert df.empty and set(err) == {"BTCUSDT", "BOOM1000"}


def test_trend_weights_sign_and_history_rule():
    idx = pd.date_range("2025-01-01", "2026-12-16", freq="D")
    rng = np.random.default_rng(1)
    up = 100 * np.exp(np.cumsum(0.002 + rng.normal(0, 0.004, len(idx))))
    down = 100 * np.exp(np.cumsum(-0.002 + rng.normal(0, 0.004, len(idx))))
    young = pd.Series(np.nan, index=idx)
    young.iloc[-40:] = 1.0 + np.arange(40) * 0.01             # only 40 days of history: no signal
    px = pd.DataFrame({"UP": up, "DOWN": down, "YOUNG": young}, index=idx)
    pos = market_signal.weights(px)
    assert pos.loc["UP", "weight"] > 0 > pos.loc["DOWN", "weight"]
    assert "YOUNG" not in pos.index
