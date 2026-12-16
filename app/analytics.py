"""Performance numbers for the dashboard, from a daily return series."""
import numpy as np
import pandas as pd

PPY = 252


def metrics(r: pd.Series) -> dict:
    r = pd.Series(r).dropna()
    if len(r) < 20:
        return dict(cagr=np.nan, vol=np.nan, sharpe=np.nan, maxdd=np.nan, days=len(r), start=None, end=None)
    eq = (1 + r).cumprod()
    sd = r.std()
    return dict(
        cagr=eq.iloc[-1] ** (PPY / len(r)) - 1,
        vol=sd * np.sqrt(PPY),
        sharpe=r.mean() / sd * np.sqrt(PPY) if sd > 0 else np.nan,
        maxdd=(eq / eq.cummax() - 1).min(),
        days=len(r),
        start=r.index[0].date(),
        end=r.index[-1].date(),
    )


def equity(r: pd.Series, start=1.0) -> pd.Series:
    return start * (1 + pd.Series(r).fillna(0.0)).cumprod()


def drawdown(r: pd.Series) -> pd.Series:
    eq = equity(r)
    return eq / eq.cummax() - 1


def yearly(r: pd.Series) -> pd.Series:
    r = pd.Series(r).dropna()
    return (1 + r).groupby(r.index.year).prod() - 1


def split_test(r: pd.Series, split) -> dict:
    """Metrics before and after `split` (a date). The part after the split is the held-out test.

    The repo's strategies use the papers' published settings, so years after the paper's sample are
    years the settings were never fitted on. A strategy whose held-out Sharpe is negative fails.
    """
    r = pd.Series(r).dropna()
    split = pd.Timestamp(split)
    before, after = r[r.index < split], r[r.index >= split]
    m_in, m_out = metrics(before), metrics(after)
    ok = bool(m_out["days"] >= 60 and not np.isnan(m_out["sharpe"]) and m_out["sharpe"] > 0)
    return {"in_sample": m_in, "held_out": m_out, "passed": ok}


def default_split(r: pd.Series) -> pd.Timestamp:
    """70% of the history in sample, the last 30% held out."""
    r = pd.Series(r).dropna()
    return r.index[int(len(r) * 0.7)] if len(r) else pd.Timestamp.today()
