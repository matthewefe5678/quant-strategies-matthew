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
