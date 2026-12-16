# Crystal Desk

A local, **simulated** paper-trading app built on this repo: 106 pairs (crypto perpetuals, Deriv synthetic
indices, forex) with TradingView charts, the repo's strategies as signals, and the repo's market-data bots.

- No broker connection, no API keys, and no code that places real orders. Fills are simulated at the last close.
- Everything the app saves lives in `app/data/` on your computer (ignored by git).
- There is no backtesting screen.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r app/requirements.txt
streamlit run app/dashboard.py       # run from the repo root so the theme in .streamlit/ is picked up
```

The app opens at http://localhost:8501. The first load fetches prices for every pair (up to a minute); after
that prices are cached for an hour on disk.

## Sections (the horizontal bar at the top)

**Markets.** Every pair, grouped by category, with its last price and 24-hour change. Pick a row to open its chart:

- *TradingView*: TradingView's Advanced Chart widget (Bybit perpetual for crypto, FX feed for forex), with
  TradingView's own drawing tools and indicators. It loads in your browser from tradingview.com.
- *Lightweight (desk data)*: TradingView's Lightweight Charts drawn with the app's own daily candles and a
  20-day average. Deriv synthetic indices always use this view.

Under the chart, *Quick trade* buys or sells a dollar amount of the pair in the simulated account.

**Portfolio.** Open a simulated account, pick a signal to follow, press *Get today's signal*, preview the orders
and execute a simulated rebalance. Signals:

- the repo's strategies that output portfolio weights (AQR TSMOM, century trend, momentum rank, betting
  against beta, currency carry, All Weather, fractional Kelly), on their stocks and ETFs
- *Trend* on any pair category, or on all pairs: the repo's century-trend idea (average sign of the 1-, 3- and
  12-month returns, sized by volatility), computed on the pairs' daily candles

**Signals.** Runs the repo's 10 data bots (macro regime, VIX curve, CFTC positioning, short volume, crypto
funding, options positioning, earnings, factor returns, 13F, insider buys). The two SEC bots need your name and
email as the SEC user agent, which the SEC requires from every automated client.

**Risk.** Limits checked on every simulated trade and rebalance:

| limit | default |
|---|---|
| max gross exposure (1.0 = no leverage) | 1.0 |
| max weight per position | 20% |
| short positions | off |
| daily loss stop: new trades blocked for the day once equity is down this much | 2% |
| simulated trading cost per side | 5 bps |

*Flatten everything* on the Portfolio tab closes all positions and always works, even when the loss stop is on.

## The pairs and where their prices come from

| category | pairs | source (public, no account or key) |
|---|---|---|
| Large caps | BTC ETH BNB XRP LINK SOL AVAX LTC BCH | USDT perpetuals: Bybit, else Binance USDT-M, else Bitget |
| Layer 1 | ADA ALGO APT ATOM BERA DOT GRAM HBAR ICP INJ KAIA KAS MOVE NEAR SEI SUI TIA TRX VET XLM XTZ | same |
| Layer 2 | ARB OP POL STRK IMX LINEA STX ZRO EIGEN WAL FIL GRT PYTH | same |
| DeFi | AERO ASTER CAKE CRV DEEP DEXE DYDX ENA JTO JUP LDO MORPHO ONDO PENDLE SKY UNI | same |
| Meme | DOGE 1000SHIB 1000BONK 1000PEPE BRETT FARTCOIN PENGU PNUT POPCAT PUMP TRUMP TURBO WIF 1000FLOKI | same |
| AI | FET RENDER GRASS KAITO VIRTUAL JASMY | same |
| Gaming | AXS GALA MANA SAND CHZ OG | same |
| Synthetic indices | Volatility 50, 75 · Boom 99, 100, 150, 500, 900, 1000 · Crash 99, 500, 1000 · Jump 10, 25, 75 | Deriv public WebSocket API (app id 1089, or set `DERIV_APP_ID`) |
| Forex | EUR/USD GBP/USD AUD/USD NZD/USD USD/JPY USD/CAD USD/CHF | Yahoo Finance |

Notes:

- `1000SHIB`, `1000PEPE`, `1000FLOKI` and `1000BONK` are quoted per 1,000 coins, as on Bybit and Binance.
- Deriv symbols are looked up by display name each time, so a renamed code does not break the list. A pair
  Deriv does not offer is shown as unavailable.
- Synthetic indices are random by design, so a trend signal on them has nothing to find.
- Forex positions are valued as units times the quote. That is exact for EUR/USD-style pairs and an
  approximation in dollars for USD/JPY-style pairs.

## Files

| file | what it is |
|---|---|
| `dashboard.py` | the Streamlit app and its theme |
| `markets.py` | the 106 pairs and their price feeds, with a one-hour cache |
| `charts.py` | the TradingView widget and the Lightweight Charts view |
| `market_signal.py` | the trend signal for the pairs |
| `runner.py` | computes today's target positions of one repo strategy |
| `paper.py` | the simulated account and the risk limits (state in `app/data/paper/portfolio.json`) |
| `prices.py` | latest prices for anything the account holds |
| `catalog.py` | the repo's strategies and bots |
| `static/lightweight-charts/` | TradingView Lightweight Charts 5.4.0 (Apache-2.0), from the official npm package, checksum verified |
| `tests/` | `python -m pytest app/tests` runs offline |

## Left out on purpose

- `astra/` (the autonomous Codex / OpenAI agent) is not used.
- The `skills/` desks need outside repositories that were not reviewed, so the app does not install or run them.
