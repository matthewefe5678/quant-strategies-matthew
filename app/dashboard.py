"""Quant strategies paper desk: a simulated paper portfolio and market signals.

    streamlit run app/dashboard.py

Simulated only: there is no broker connection and no code that places real orders.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

APP = Path(__file__).resolve().parent
ROOT = APP.parent
sys.path.insert(0, str(APP))

import prices as px_mod  # noqa: E402
from catalog import BOTS, STRATEGIES  # noqa: E402
from paper import Limits, PaperAccount, RiskLimitError  # noqa: E402

RUNS = APP / "data" / "runs"
BOT_OUT = APP / "data" / "bots"
TIMEOUT = 900

st.set_page_config(page_title="Quant paper desk", layout="wide")
st.title("Quant paper desk")
st.caption("Simulated paper trading only. No broker, no API keys, no real orders.")


# ---------------------------------------------------------------- helpers

def load_run(slug):
    d = RUNS / slug
    if not (d / "meta.json").exists():
        return None
    run = {"meta": json.loads((d / "meta.json").read_text(encoding="utf-8")),
           "output": (d / "output.txt").read_text(encoding="utf-8") if (d / "output.txt").exists() else ""}
    run["positions"] = pd.read_csv(d / "positions.csv", index_col=0) if (d / "positions.csv").exists() else None
    return run


def run_strategy(slug):
    cmd = [sys.executable, str(APP / "runner.py"), slug]
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=TIMEOUT,
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))


def target_weights(run):
    pos = run["positions"] if run else None
    if pos is None or "weight" not in pos.columns:
        return {}
    return {str(t): float(w) for t, w in pos["weight"].dropna().items()}


tab_paper, tab_sig = st.tabs(["Paper portfolio", "Market signals"])

# ---------------------------------------------------------------- signals

with tab_sig:
    st.write("The data bots read free public sources (FRED, Cboe, CFTC, FINRA, SEC, Yahoo Finance). They need no keys.")
    ua = st.text_input("SEC user agent (your name and email, required by the SEC for the two SEC bots)",
                       os.environ.get("SEC_USER_AGENT", ""))
    for slug, desc, needs_sec in BOTS:
        with st.expander(f"{slug}: {desc}"):
            f = BOT_OUT / f"{slug}.txt"
            disabled = needs_sec and not ua.strip()
            if st.button("Run", key=f"bot_{slug}", disabled=disabled):
                BOT_OUT.mkdir(parents=True, exist_ok=True)
                env = dict(os.environ, PYTHONIOENCODING="utf-8")
                if ua.strip():
                    env["SEC_USER_AGENT"] = ua.strip()
                with st.spinner(f"Running {slug}..."):
                    try:
                        p = subprocess.run([sys.executable, str(ROOT / "bots" / slug / "bot.py")], cwd=str(ROOT),
                                           capture_output=True, text=True, timeout=TIMEOUT, env=env)
                        f.write_text(p.stdout + ("\n" + p.stderr if p.returncode else ""), encoding="utf-8")
                    except subprocess.TimeoutExpired:
                        f.write_text(f"stopped after {TIMEOUT} s", encoding="utf-8")
            if disabled:
                st.caption("Enter the SEC user agent above to run this one.")
            if f.exists():
                st.code(f.read_text(encoding="utf-8"))

# ---------------------------------------------------------------- paper portfolio

with tab_paper:
    acct = PaperAccount()
    if not acct.exists:
        st.subheader("Open a simulated account")
        cap = st.number_input("Starting capital ($)", 1000.0, 1e9, 100000.0, 1000.0)
        if st.button("Open account", type="primary"):
            acct.open(cap)
            st.rerun()
    else:
        lim = acct.limits
        with st.sidebar:
            st.header("Risk limits")
            new = Limits(
                max_gross=st.slider("Max gross exposure (1.0 = no leverage)", 0.1, 1.0, lim.max_gross, 0.05),
                max_weight=st.slider("Max weight per position", 0.01, 0.5, lim.max_weight, 0.01),
                allow_short=st.checkbox("Allow short positions", lim.allow_short),
                max_daily_loss=st.slider("Daily loss stop", 0.005, 0.10, lim.max_daily_loss, 0.005, format="%.3f"),
                cost_bps=st.number_input("Simulated cost (bps per side)", 0.0, 100.0, lim.cost_bps, 0.5),
            )
            if new != lim:
                acct.set_limits(new)

        held = list(acct.state["positions"])
        tradable = [s for s in STRATEGIES if s.tradable]
        strat = st.selectbox("Strategy to follow", tradable, format_func=lambda s: s.name, key="paper_strat")
        st.caption(strat.summary)
        if st.button("Get today's signal"):
            with st.spinner(f"Computing today's target weights for {strat.name} (can take a few minutes)..."):
                try:
                    p = run_strategy(strat.slug)
                    if p.returncode != 0:
                        st.error(p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr[-500:])
                except subprocess.TimeoutExpired:
                    st.error(f"Stopped after {TIMEOUT} s.")
            st.session_state.pop("prices", None)
        run = load_run(strat.slug)
        targets = target_weights(run)

        if st.button("Refresh prices"):
            st.session_state.pop("prices", None)
        need = sorted(set(held) | set(targets))
        if "prices" not in st.session_state or not set(need) <= set(st.session_state["prices"]):
            try:
                st.session_state["prices"] = px_mod.latest(need)
            except Exception as e:
                st.warning(f"Could not load prices ({e}). Using the last known prices.")
                st.session_state["prices"] = {}
        prices = {**acct.state["last_prices"], **st.session_state["prices"]}

        try:
            eq = acct.equity(prices)
            c = st.columns(4)
            c[0].metric("Equity", f"${eq:,.0f}", f"{eq / acct.state['start_capital'] - 1:.2%} since start")
            c[1].metric("Cash", f"${acct.state['cash']:,.0f}")
            c[2].metric("Today", f"{-acct.daily_loss(prices):.2%}")
            c[3].metric("Following", acct.state.get("strategy") or "nothing")
        except KeyError as e:
            st.error(f"Missing price: {e}")

        if run is None or not targets:
            st.info("Press Get today's signal to compute this strategy's target weights.")
        else:
            st.caption(f"Signal computed {run['meta']['finished']}")
            with st.expander("Target weights"):
                st.dataframe(run["positions"], width="stretch")
            missing = [t for t in targets if t not in prices]
            if missing:
                st.warning("No price for: " + ", ".join(missing) + ". Those are skipped.")
            w, orders = acct.plan(targets, prices)
            st.markdown("**Orders this rebalance would place (simulated)**")
            if orders:
                st.dataframe(pd.DataFrame(orders), width="stretch")
            else:
                st.write("Already on target.")
            if st.button("Execute simulated rebalance", type="primary", disabled=not orders):
                try:
                    acct.rebalance(targets, prices, strategy=strat.slug)
                    st.success("Done.")
                    st.rerun()
                except RiskLimitError as e:
                    st.error(str(e))

        st.subheader("Holdings")
        try:
            h = acct.holdings(prices)
            st.dataframe(pd.DataFrame(h) if h else pd.DataFrame(columns=["ticker", "shares"]), width="stretch")
        except KeyError as e:
            st.error(f"Missing price: {e}")

        a, b, c = st.columns(3)
        if a.button("Mark to market"):
            acct.mark(prices)
            st.rerun()
        if b.button("Flatten everything (kill switch)"):
            acct.flatten(prices)
            st.rerun()
        if c.checkbox("I want to delete this account") and c.button("Delete account"):
            acct.reset()
            st.rerun()

        marks = pd.DataFrame(acct.state["marks"])
        if len(marks) > 1:
            marks["time"] = pd.to_datetime(marks["time"])
            st.plotly_chart(go.Figure(go.Scatter(x=marks["time"], y=marks["equity"], mode="lines+markers"))
                            .update_layout(height=260, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="equity $"),
                            width="stretch")
        if acct.state["trades"]:
            st.subheader("Trade log")
            st.dataframe(pd.DataFrame(acct.state["trades"]).iloc[::-1], width="stretch")
