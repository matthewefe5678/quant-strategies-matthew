# Quant paper desk

A local dashboard over this repo's strategies and data bots, with a **simulated** paper-trading account.

- No broker connection, no API keys, and no code that places real orders.
- Everything the app saves lives in `app/data/` on your computer (ignored by git).
- Backtests show what happened on past data. They do not predict future returns.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r app/requirements.txt
streamlit run app/dashboard.py
```

The dashboard opens at http://localhost:8501.

## What it does

**Strategies tab.** Pick one of the 14 strategies and press *Run backtest*. The strategy script runs unchanged in a
separate process (`app/runner.py`), and the app shows:

- CAGR, volatility, Sharpe and max drawdown, the equity curve against the strategy's benchmark, and the drawdown
- a **held-out test**: metrics before and after a split date (default: the last 30% of the history is held out).
  A strategy whose Sharpe after the split is not positive is marked KILL
- calendar-year returns and today's target positions

**Market signals tab.** Runs the 10 data bots (macro regime, VIX curve, CFTC positioning, short volume, crypto funding,
options positioning, earnings, factor returns, 13F and insider buys) and shows their output. The two SEC bots need a
name and email as the SEC user agent, which the SEC requires from every automated client.

**Paper portfolio tab.** Open a simulated account with any starting capital, pick a paper-tradable strategy
(one that outputs portfolio weights: AQR TSMOM, century trend, momentum rank, betting against beta, currency carry,
All Weather, fractional Kelly), preview the orders, and execute a simulated rebalance at the latest close.

Risk limits (sidebar), checked on every rebalance:

| limit | default |
|---|---|
| max gross exposure (1.0 = no leverage) | 1.0 |
| max weight per position | 20% |
| short positions | off |
| daily loss stop: rebalances blocked for the day once equity is down this much | 2% |
| simulated trading cost per side | 5 bps |

*Flatten everything* closes all positions and always works, even when the loss stop is on.

## Files

| file | what it is |
|---|---|
| `dashboard.py` | the Streamlit app |
| `runner.py` | runs one strategy and saves its return series and positions to `app/data/runs/<slug>/` |
| `paper.py` | the simulated account and risk limits (state in `app/data/paper/portfolio.json`) |
| `analytics.py` | metrics, drawdown, yearly returns, held-out test |
| `prices.py` | latest closes through the repo's cached yfinance loader |
| `catalog.py` | the list of strategies and bots |
| `tests/` | `python -m pytest app/tests` runs offline on synthetic prices |

## What was left out on purpose

- `astra/` (the autonomous Codex / OpenAI agent) is not used.
- The `skills/` desks need outside repositories that were not reviewed, so the app does not install or run them.
