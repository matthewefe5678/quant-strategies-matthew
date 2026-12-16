# Quant paper desk

A local dashboard that paper-trades this repo's strategies in a **simulated** account, plus the repo's market-signal bots.

- No broker connection, no API keys, and no code that places real orders.
- Everything the app saves lives in `app/data/` on your computer (ignored by git).
- There is no backtesting screen: the app goes straight to today's signal and the paper account.

## Run it

```bash
python -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r app/requirements.txt
streamlit run app/dashboard.py
```

The dashboard opens at http://localhost:8501.

## What it does

**Paper portfolio tab.** Open a simulated account with any starting capital and pick a strategy that outputs
portfolio weights (AQR TSMOM, century trend, momentum rank, betting against beta, currency carry, All Weather,
fractional Kelly). Press *Get today's signal* to compute its target weights, preview the orders, and execute a
simulated rebalance at the latest close. The strategy scripts still read their price history internally to
build today's weights, but the app shows no past performance.

Risk limits (sidebar), checked on every rebalance:

| limit | default |
|---|---|
| max gross exposure (1.0 = no leverage) | 1.0 |
| max weight per position | 20% |
| short positions | off |
| daily loss stop: rebalances blocked for the day once equity is down this much | 2% |
| simulated trading cost per side | 5 bps |

*Flatten everything* closes all positions and always works, even when the loss stop is on.

**Market signals tab.** Runs the 10 data bots (macro regime, VIX curve, CFTC positioning, short volume, crypto funding,
options positioning, earnings, factor returns, 13F and insider buys) and shows their output. The two SEC bots need a
name and email as the SEC user agent, which the SEC requires from every automated client.

## Files

| file | what it is |
|---|---|
| `dashboard.py` | the Streamlit app |
| `runner.py` | runs one strategy and saves today's target positions to `app/data/runs/<slug>/` |
| `paper.py` | the simulated account and risk limits (state in `app/data/paper/portfolio.json`) |
| `prices.py` | latest closes through the repo's cached yfinance loader |
| `catalog.py` | the list of strategies and bots |
| `tests/` | `python -m pytest app/tests` runs offline on synthetic prices |

## What was left out on purpose

- `astra/` (the autonomous Codex / OpenAI agent) is not used.
- The `skills/` desks need outside repositories that were not reviewed, so the app does not install or run them.
