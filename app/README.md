# Crystal Desk

A local, **simulated** paper-trading app built on this repo: 106 pairs (crypto perpetuals, Deriv synthetic
indices, forex) with TradingView charts, the repo's strategies as signals, and the repo's market-data bots.

- No broker connection, no API keys, and no code that places real orders. Fills are simulated at the last close.
- Everything the app saves lives in `app/data/` on your computer (ignored by git).
- There is no backtesting screen.

## Windows desktop app

Download `CrystalDesk-Setup-X.Y.Z.exe` from the [releases](../../releases) and run it. It installs for your
user only (no administrator rights) into `%LOCALAPPDATA%\Programs\Crystal Desk`, with its own Python, and adds
a Start menu and desktop shortcut. The app opens in its own window.

The installer is not code-signed, so Windows SmartScreen may say "Windows protected your PC" the first time:
choose *More info*, then *Run anyway*.

**Updates.** The app checks the releases when it starts and every 3 hours. When a newer version is out it shows
a banner and a desktop notification, and with *Install updates automatically* on (Settings, on by default) it
downloads the new setup file, checks its SHA-256, installs it silently and reopens. Your account, settings and
alerts are kept.

**Releasing an update** (for you, the developer): set the new version in `app/version.py` (for example
`1.0.1`), commit and push. The *Windows release* workflow (`.github/workflows/windows-release.yml`) builds the
installer and publishes release `v1.0.1`; installed apps pick it up.

## Run it from source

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

- *Signals chart* (default): TradingView's Lightweight Charts drawn with the app's own candles, a 20-period
  average and the signal markers. Deriv synthetic indices always use this view.
- *TradingView Advanced*: TradingView's Advanced Chart widget (Bybit perpetual for crypto, FX feed for forex),
  with TradingView's own drawing tools and indicators. It loads from tradingview.com.

Under the chart, *Quick trade* buys or sells a dollar amount of the pair in the simulated account.

Timeframes: weekly, daily, 4 hours, 1 hour, 5 minutes and 1 minute. The chart and prices reload every
10 minutes by default (Settings). The *Signals chart* marks every buy and sell signal with its time; the arrows
in its corner jump between them (⏮ oldest, ◀ older, ▶ newer, ⏭ newest, or the keyboard arrows), and the selected
signal shows its entry, stop loss and target.

**Signals.** Every buy and sell signal across the pairs you pick, for a timeframe and time window: time, pair,
side, entry, target, stop loss and whether it is still active. Entry is the close of the signal candle, the stop
loss 2 ATR(14) away (the Turtle 2N stop) and the target 3 ATR away; both multiples are in Settings. Signals the
alert watcher detected are listed too, with the time it found them.

**Portfolio.** Open a simulated account, pick a signal to follow, press *Get today's signal*, preview the orders
and execute a simulated rebalance. Signals:

- the repo's strategies that output portfolio weights (AQR TSMOM, century trend, momentum rank, betting
  against beta, currency carry, All Weather, fractional Kelly), on their stocks and ETFs
- *Trend* on any pair category, or on all pairs: the repo's century-trend idea (average sign of the 1-, 3- and
  12-month returns, sized by volatility), computed on the pairs' daily candles

**Alerts.** Pick the signals to watch and how often to check. An alert fires when one opens, flips or exits a
position, with its entry, stop loss and target. Alerts show in the tab, as pop-ups and as browser
notifications while the app is open, and as desktop notifications from the background watcher, which keeps
checking with the app closed until you stop it (`python app/alerts.py watch` does the same from a terminal).
A new BUY or SELL signal also plays the signal sound (`app/static/sounds/alert.mp3`) for the time set in
Settings, 10 seconds by default; exits stay silent.

**Market data.** Runs the repo's 10 data bots (macro regime, VIX curve, CFTC positioning, short volume, crypto
funding, options positioning, earnings, factor returns, 13F, insider buys). The two SEC bots need your name and
email as the SEC user agent, which the SEC requires from every automated client.

**Settings.** Chart refresh interval (10 minutes by default), default timeframe and chart, stop loss and target
distances, the Signals tab's default window, the signal sound (on or off, and how many seconds it plays, with a
test button), the Deriv app id, automatic updates, and the risk limits, checked
on every simulated trade and rebalance:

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
| `markets.py` | the 106 pairs, their price feeds and timeframes, with a short cache |
| `charts.py` | the TradingView widget and the Lightweight Charts view |
| `market_signal.py` | the trend signal for the pairs, its history, and entry, stop and target levels |
| `runner.py` | computes today's target positions of one repo strategy |
| `paper.py` | the simulated account and the risk limits (state in `app/data/paper/portfolio.json`) |
| `prices.py` | latest prices for anything the account holds |
| `catalog.py` | the repo's strategies and bots |
| `alerts.py` | signal change detection, the background watcher and desktop notifications |
| `settings.py` | your preferences (`app/data/settings.json`) |
| `updater.py`, `version.py` | update checks and installs for the desktop app |
| `../desktop/` | the desktop launcher, the Inno Setup script and the icon |
| `static/lightweight-charts/` | TradingView Lightweight Charts 5.4.0 (Apache-2.0), from the official npm package, checksum verified |
| `tests/` | `python -m pytest app/tests` runs offline |

## Left out on purpose

- `astra/` (the autonomous Codex / OpenAI agent) is not used.
- The `skills/` desks need outside repositories that were not reviewed, so the app does not install or run them.
