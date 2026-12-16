"""Latest prices for the paper account, through the repo's own cached yfinance loader."""
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "strategies") not in sys.path:
    sys.path.insert(0, str(ROOT / "strategies"))


def latest(tickers) -> dict:
    """{ticker: last adjusted close}. Tickers with no data are left out."""
    from _lib import data

    tickers = sorted({t for t in tickers if t})
    if not tickers:
        return {}
    px = data.prices(tickers, (date.today() - timedelta(days=20)).isoformat())
    if px is None or px.empty:
        return {}
    last = px.ffill().iloc[-1]
    return {t: float(v) for t, v in last.items() if v == v and v > 0}
