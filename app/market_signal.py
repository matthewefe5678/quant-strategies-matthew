"""Trend signal for the extra markets, after the repo's aqr-century-trend strategy.

For each instrument: the average sign of its 1-, 3- and 12-month returns (only the look-backs its history
covers; at least 3 months of history is required), sized to `target_vol` with an EWMA volatility estimate,
and split equally across the instruments. The output has the same shape as a strategy's positions file,
so the paper account follows it like any other strategy. The risk limits then cap every weight.

Synthetic indices are random by construction, so a trend signal on them has no edge to find.
"""
import datetime as dt
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP.parent / "strategies"))

from _lib import bt  # noqa: E402

import markets  # noqa: E402

RUNS = APP / "data" / "runs"
LOOKBACKS = (1, 3, 12)


def slug_for(category):
    return "markets-" + "".join(c if c.isalnum() else "-" for c in category.lower()).strip("-").replace("--", "-")


def weights(px: pd.DataFrame, target_vol=0.40, ppy=365) -> pd.DataFrame:
    px = px.sort_index().ffill()
    rets = px.pct_change(fill_method=None)
    today = px.index[-1:]
    sigs = []
    for m in LOOKBACKS:
        r = bt.lookback_return(px, today, m).iloc[0]
        first = px.apply(lambda s: s.first_valid_index())
        enough = first <= today[0] - pd.DateOffset(months=m)
        sigs.append(np.sign(r).where(enough))
    sig = pd.concat(sigs, axis=1).mean(axis=1)                    # NaN where not even 1 month of history
    has3 = px.apply(lambda s: s.first_valid_index()) <= today[0] - pd.DateOffset(months=3)
    sig = sig.where(has3)
    vol = bt.ewm_vol(rets, com=30, ppy=ppy).iloc[-1]
    w = (sig * (target_vol / vol)).replace([np.inf, -np.inf], np.nan)
    n = w.notna().sum()
    w = w / n if n else w
    return pd.DataFrame({"weight": w, "signal": sig, "ex_ante_vol": vol, "last_close": px.iloc[-1]}).dropna(subset=["weight"])


def run(category, target_vol=0.40):
    """Compute today's weights for one category (or "All markets") and save them like a strategy run."""
    insts = markets.ALL if category == "All markets" else markets.CATEGORIES[category]
    started = dt.datetime.now().isoformat(timespec="seconds")
    px, errors = markets.histories([i.id for i in insts])
    out = RUNS / slug_for(category)
    out.mkdir(parents=True, exist_ok=True)
    meta = {"slug": slug_for(category), "category": category, "started": started, "errors": errors}
    if px.empty:
        meta["status"] = "error: no prices"
        if (out / "positions.csv").exists():
            (out / "positions.csv").unlink()
    else:
        pos = weights(px, target_vol)
        pos.sort_values("weight").to_csv(out / "positions.csv", index_label="name")
        meta["status"] = "ok"
    meta["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    (out / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    (out / "output.txt").write_text("\n".join(f"{k}: {v}" for k, v in errors.items()) or "all prices loaded",
                                    encoding="utf-8")
    return meta


# ---------------------------------------------------------------- signal history, for the chart and the Signals tab

ATR_DAYS = 14
# stop loss and target distances in ATR are set in the Settings tab (defaults: 2 ATR, the Turtle 2N stop
# from strategies/turtle-trading, and a 3 ATR target)


LOOKBACK_BARS = (20, 60, 240)     # intraday charts: fast, medium and slow look-backs counted in candles


def directions(close: pd.Series, tf="1D") -> pd.Series:
    """Trend direction (+1 long, -1 short, 0 flat) on every candle, with the same rule as `weights`.

    Daily and weekly candles use the 1-, 3- and 12-month look-backs; intraday candles use 20, 60 and 240
    candles instead. NaN until the medium look-back is covered; the slow one joins once it is covered.
    """
    close = close.dropna().sort_index()
    if close.empty:
        return pd.Series(dtype=float)
    if tf not in ("1D", "1W"):
        signs = [np.sign(close / close.shift(n) - 1.0) for n in LOOKBACK_BARS]   # NaN until n candles exist
        sig = pd.concat(signs, axis=1).mean(axis=1)
        sig[close.index < close.index[min(LOOKBACK_BARS[1], len(close) - 1)]] = np.nan
        return np.sign(sig)
    idx, first = close.index, close.index[0]
    signs = []
    for m in LOOKBACKS:
        past = close.reindex(idx - pd.DateOffset(months=m), method="pad").values
        r = pd.Series(close.values / past - 1.0, index=idx)
        signs.append(np.sign(r).where(idx >= first + pd.DateOffset(months=m)))
    sig = pd.concat(signs, axis=1).mean(axis=1)
    sig = sig.where(idx >= first + pd.DateOffset(months=3))
    return np.sign(sig)


def atr(df: pd.DataFrame, n=ATR_DAYS) -> pd.Series:
    prev = df["close"].shift(1)
    tr = pd.concat([df["high"] - df["low"], (df["high"] - prev).abs(), (df["low"] - prev).abs()], axis=1).max(axis=1)
    return tr.rolling(n, min_periods=n).mean()


def levels(entry: float, atr_value: float, side: str):
    """(stop, target) for a BUY or SELL entered at `entry`. The ATR multiples come from the Settings tab."""
    import settings
    cfg = settings.load()
    s = 1 if side == "BUY" else -1
    if not atr_value or atr_value != atr_value:
        return None, None
    return entry - s * float(cfg["stop_atr"]) * atr_value, entry + s * float(cfg["target_atr"]) * atr_value


def events(df: pd.DataFrame, tf="1D") -> list:
    """Every change of direction in a daily OHLC frame: BUY (to long), SELL (to short), EXIT (to flat).

    Entry is the close of the signal candle; stop and target come from the ATR at that candle.
    """
    if df is None or df.empty:
        return []
    d = directions(df["close"], tf).dropna()
    a = atr(df)
    out, prev = [], None
    for t, x in d.items():
        x = int(x)
        if prev is not None and x != prev:
            side = {1: "BUY", -1: "SELL", 0: "EXIT"}[x]
            entry = float(df.at[t, "close"])
            stop, target = levels(entry, float(a.get(t, np.nan)), side) if side != "EXIT" else (None, None)
            out.append({"time": t, "side": side, "entry": entry, "stop": stop, "target": target})
        prev = x
    return out


def levels_now(inst_id: str, side: str):
    """(entry, stop, target) for a signal on a pair right now: last close and the latest ATR."""
    got, _ = markets.ohlc([inst_id])
    df = got.get(inst_id)
    if df is None or df.empty:
        return None, None, None
    entry = float(df["close"].iloc[-1])
    stop, target = levels(entry, float(atr(df).iloc[-1]), side)
    return entry, stop, target
