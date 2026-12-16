"""Runs real strategies of the repo on synthetic prices (no network) and checks what the runner saves."""
import numpy as np
import pandas as pd
import pytest

import analytics as an
import runner
from _lib import data


def fake_prices(tickers, start, end=None, ohlcv=False):
    idx = pd.bdate_range(start, "2024-12-31")
    rng = np.random.default_rng(0)
    tickers = sorted(set(tickers))
    r = rng.normal(0.0003, 0.012, (len(idx), len(tickers)))
    close = pd.DataFrame(100 * np.exp(np.cumsum(r, axis=0)), index=idx, columns=tickers)
    if not ohlcv:
        return close
    return {"open": close * 0.999, "high": close * 1.01, "low": close * 0.99, "close": close,
            "volume": pd.DataFrame(1e6, index=idx, columns=tickers)}


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    monkeypatch.setattr(data, "prices", fake_prices)
    monkeypatch.setattr(data, "risk_free_daily", lambda index: pd.Series(0.0, index=index))

    def no_net(*a, **k):
        raise RuntimeError("network disabled in tests")
    monkeypatch.setattr(data, "_get", no_net)


@pytest.mark.parametrize("slug", ["aqr-tsmom", "aqr-century-trend", "aqr-momentum-rank"])
def test_runner_captures_returns_and_weights(slug, tmp_path):
    meta = runner.run(slug, ["--start", "2015-01-01"], out_dir=tmp_path)
    assert meta["status"] == "ok", (tmp_path / "output.txt").read_text()
    R = pd.read_csv(tmp_path / "returns.csv", index_col=0, parse_dates=True)
    assert len(R) > 500
    pos = pd.read_csv(tmp_path / "positions.csv", index_col=0)
    assert "weight" in pos.columns
    res = an.split_test(R.iloc[:, 0], an.default_split(R.iloc[:, 0]))
    assert res["held_out"]["days"] > 100


def test_runner_reports_failure(tmp_path, monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("no network")
    monkeypatch.setattr(data, "prices", boom)
    meta = runner.run("aqr-tsmom", [], out_dir=tmp_path)
    assert meta["status"].startswith("error")
    assert not (tmp_path / "returns.csv").exists()
