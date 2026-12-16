"""Registry of the repo's strategies and data bots, as the app uses them.

`tradable=True` means the strategy writes a `weight` column (share of capital per ticker), so the
paper portfolio can follow it. The others are research tools: the app shows their output but does not trade them.
"""
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


@dataclass(frozen=True)
class Strategy:
    slug: str
    name: str
    family: str
    tradable: bool
    summary: str

    @property
    def script(self) -> Path:
        d = ROOT / "strategies" / self.slug
        return d / ("run.py" if self.slug == "worldquant-101-alphas" else "strategy.py")


STRATEGIES = [
    Strategy("aqr-tsmom", "AQR time series momentum", "Trend", True,
             "Long ETFs with a positive 12-month return, short the rest, each sized to a volatility target."),
    Strategy("aqr-century-trend", "AQR century of trend", "Trend", True,
             "Blend of 1-, 3- and 12-month trend signals on ETFs at 10% volatility."),
    Strategy("turtle-trading", "Turtle breakouts", "Trend", False,
             "Donchian breakouts with N-based sizing, pyramiding and 2N stops."),
    Strategy("aqr-momentum-rank", "AQR momentum rank", "Momentum", True,
             "Rank-weighted long-short momentum on 65 large US stocks."),
    Strategy("aqr-betting-against-beta", "AQR betting against beta", "Factor", True,
             "Long low-beta, short high-beta US stocks, each side scaled to beta 1."),
    Strategy("aqr-carry-currency", "AQR currency carry", "Factor", True,
             "Long high-yield, short low-yield currencies against the dollar."),
    Strategy("fama-french-factors", "Fama-French factors", "Factor", False,
             "Rebuilds SMB and HML and trades the idea with ETFs."),
    Strategy("worldquant-101-alphas", "WorldQuant 101 alphas", "Factor", False,
             "86 of the 101 formulaic alphas with their one-year information coefficient."),
    Strategy("pairs-trading-gatev", "Pairs trading (Gatev)", "Mean reversion", False,
             "Distance-method pairs trading on 65 large US stocks."),
    Strategy("avellaneda-lee-stat-arb", "Avellaneda-Lee stat arb", "Mean reversion", False,
             "S-score mean reversion of stock residuals hedged with sector ETFs."),
    Strategy("bridgewater-all-weather", "All Weather risk parity", "Allocation", True,
             "Equal risk in four growth and inflation environments, built from ETFs."),
    Strategy("thorp-kelly-sizing", "Thorp fractional Kelly", "Sizing", True,
             "Fractional-Kelly sizing of a small ETF set, the rest in cash."),
    Strategy("bollerslev-variance-risk-premium", "Variance risk premium", "Volatility", False,
             "Regression of SPY returns on the VIX variance risk premium, plus a timing rule."),
    Strategy("almgren-chriss-execution", "Almgren-Chriss execution", "Execution", False,
             "Optimal schedule for selling a large block, trading cost against risk."),
]
BY_SLUG = {s.slug: s for s in STRATEGIES}

# The data bots: (slug, description, needs SEC_USER_AGENT)
BOTS = [
    ("macro-regime", "FRED yield curve, credit spreads, Sahm rule, CPI: a red-flag regime table", False),
    ("vix-term-structure", "VIX9D / VIX / VIX3M / VIX6M contango or backwardation", False),
    ("cftc-hedge-fund-positioning", "CFTC leveraged-fund net positions in index and rate futures", False),
    ("factor-monitor", "Recent returns of Fama-French, momentum and AQR quality factors", False),
    ("short-volume", "FINRA short volume ratio against its 20-day average", False),
    ("crypto-funding-oi", "Perpetual futures funding rates and open interest (public data)", False),
    ("options-positioning", "SPY and QQQ put/call ratios and key strikes", False),
    ("earnings-calendar-drift", "Upcoming earnings and last surprise for a watchlist", False),
    ("sec-13f-tracker", "What big funds bought and sold in their last two 13F filings", True),
    ("insider-buys", "Largest open-market insider purchases from SEC Form 4", True),
]
