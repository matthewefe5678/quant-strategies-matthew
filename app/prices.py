"""Latest prices for the paper account: the extra markets through app/markets.py, everything else through
the repo's cached yfinance loader."""
import sys
from datetime import date, timedelta
from pathlib import Path

import markets

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "strategies") not in sys.path:
    sys.path.insert(0, str(ROOT / "strategies"))


def latest(tickers) -> dict:
    """{ticker: last close}. Tickers with no data are left out."""
    from _lib import data

    tickers = sorted({t for t in tickers if t})
    out = markets.latest([t for t in tickers if markets.is_market(t)])
    rest = [t for t in tickers if not markets.is_market(t)]
    if rest:
        px = data.prices(rest, (date.today() - timedelta(days=20)).isoformat())
        if px is not None and not px.empty:
            last = px.ffill().iloc[-1]
            out.update({t: float(v) for t, v in last.items() if v == v and v > 0})
    return out
