"""Quant strategies paper desk: backtests, signals and a simulated paper portfolio.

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

import analytics as an  # noqa: E402
import prices as px_mod  # noqa: E402
from catalog import BOTS, BY_SLUG, STRATEGIES  # noqa: E402
from paper import Limits, PaperAccount, RiskLimitError  # noqa: E402

RUNS = APP / "data" / "runs"
BOT_OUT = APP / "data" / "bots"
TIMEOUT = 900

st.set_page_config(page_title="Quant paper desk", layout="wide")
st.title("Quant paper desk")
st.caption("Simulated paper trading only. No broker, no API keys, no real orders. Past backtests do not predict future returns.")


# ---------------------------------------------------------------- helpers

def load_run(slug):
    d = RUNS / slug
    if not (d / "meta.json").exists():
        return None
    run = {"meta": json.loads((d / "meta.json").read_text(encoding="utf-8")),
           "output": (d / "output.txt").read_text(encoding="utf-8") if (d / "output.txt").exists() else ""}
    run["returns"] = pd.read_csv(d / "returns.csv", index_col=0, parse_dates=True) if (d / "returns.csv").exists() else None
    run["positions"] = pd.read_csv(d / "positions.csv", index_col=0) if (d / "positions.csv").exists() else None
    return run


def run_strategy(slug, start, cost):
    cmd = [sys.executable, str(APP / "runner.py"), slug]
    if slug != "worldquant-101-alphas":
        cmd += ["--start", start.isoformat(), "--cost-bps", f"{cost:g}"]
    return subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True, timeout=TIMEOUT,
                          env=dict(os.environ, PYTHONIOENCODING="utf-8"))


def target_weights(run):
    pos = run["positions"] if run else None
    if pos is None or "weight" not in pos.columns:
        return {}
    return {str(t): float(w) for t, w in pos["weight"].dropna().items()}


def pct(x):
    return "n/a" if x is None or pd.isna(x) else f"{x:.1%}"


def num(x):
    return "n/a" if x is None or pd.isna(x) else f"{x:.2f}"


def metric_row(m):
    c = st.columns(4)
    c[0].metric("CAGR", pct(m["cagr"]))
    c[1].metric("Volatility", pct(m["vol"]))
    c[2].metric("Sharpe", num(m["sharpe"]))
    c[3].metric("Max drawdown", pct(m["maxdd"]))


tab_bt, tab_sig, tab_paper = st.tabs(["Strategies", "Market signals", "Paper portfolio"])

# ---------------------------------------------------------------- strategies

with tab_bt:
    fams = sorted({s.family for s in STRATEGIES})
    left, right = st.columns([1, 3])
    with left:
        fam = st.selectbox("Family", ["All"] + fams)
        choices = [s for s in STRATEGIES if fam == "All" or s.family == fam]
        strat = st.selectbox("Strategy", choices, format_func=lambda s: s.name)
        st.write(strat.summary)
        st.caption("Paper-tradable" if strat.tradable else "Research only: no portfolio weights to follow")
        start = st.date_input("Backtest start", pd.Timestamp("2010-01-01"), disabled=strat.slug == "worldquant-101-alphas")
        cost = st.number_input("Cost per trade (bps)", 0.0, 100.0, 5.0, 0.5,
                               disabled=strat.slug == "worldquant-101-alphas")
        if st.button("Run backtest", type="primary"):
            with st.spinner(f"Running {strat.name} (can take several minutes)..."):
                try:
                    p = run_strategy(strat.slug, start, cost)
                    (st.success if p.returncode == 0 else st.error)(p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr[-500:])
                except subprocess.TimeoutExpired:
                    st.error(f"Stopped after {TIMEOUT} s.")
        with st.expander("Strategy notes (SKILL.md)"):
            sk = ROOT / "strategies" / strat.slug / "SKILL.md"
            st.markdown(sk.read_text(encoding="utf-8") if sk.exists() else "none")

    with right:
        run = load_run(strat.slug)
        if run is None:
            st.info("No run yet. Press Run backtest.")
        else:
            meta = run["meta"]
            st.caption(f"Last run {meta['finished']} · status: {meta['status']}")
            R = run["returns"]
            if R is not None and len(R.columns):
                main_col = R.columns[0]
                r = R[main_col].dropna()
                st.subheader(main_col)
                metric_row(an.metrics(r))

                fig = go.Figure()
                for c in R.columns:
                    fig.add_trace(go.Scatter(x=R.index, y=an.equity(R[c].dropna()), name=c))
                fig.update_layout(height=360, margin=dict(l=0, r=0, t=30, b=0), yaxis_title="growth of 1",
                                  legend=dict(orientation="h"))
                st.plotly_chart(fig, width="stretch")

                dd = an.drawdown(r)
                fig2 = go.Figure(go.Scatter(x=dd.index, y=dd, fill="tozeroy", name="drawdown"))
                fig2.update_layout(height=180, margin=dict(l=0, r=0, t=10, b=0), yaxis_tickformat=".0%")
                st.plotly_chart(fig2, width="stretch")

                st.subheader("Held-out test")
                st.caption("Settings are judged on years they were not tuned on. The strategy fails if its Sharpe after the split is not positive.")
                split = st.date_input("Split date", an.default_split(r).date(), key=f"split_{strat.slug}")
                res = an.split_test(r, split)
                a, b = st.columns(2)
                with a:
                    st.markdown("**Before the split (in sample)**")
                    metric_row(res["in_sample"])
                with b:
                    st.markdown("**After the split (held out)**")
                    metric_row(res["held_out"])
                (st.success if res["passed"] else st.error)("PASS" if res["passed"] else "KILL: the held-out period does not hold up")

                st.subheader("Calendar-year returns")
                yr = pd.DataFrame({c: an.yearly(R[c]) for c in R.columns})
                st.dataframe(yr.style.format("{:.1%}"), width="stretch")
            if run["positions"] is not None:
                st.subheader("Today's target positions")
                st.dataframe(run["positions"], width="stretch")
            with st.expander("Full output"):
                st.code(run["output"] or "(empty)")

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
            st.info(f"Run a backtest of {strat.name} on the Strategies tab first: it produces today's target weights.")
        else:
            st.caption(f"Targets from the run of {run['meta']['finished']}")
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
