"""Crystal Desk: simulated paper trading over this repo's strategies, crypto, synthetic indices and forex.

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

import alerts  # noqa: E402
import charts  # noqa: E402
import market_signal  # noqa: E402
import markets  # noqa: E402
import prices as px_mod  # noqa: E402
import settings  # noqa: E402
import updater  # noqa: E402
from catalog import BOTS, STRATEGIES  # noqa: E402
from paper import Limits, PaperAccount, RiskLimitError  # noqa: E402

RUNS = APP / "data" / "runs"
BOT_OUT = APP / "data" / "bots"
TIMEOUT = 900
C = charts.CRYSTAL
CFG = settings.load()
TF_KEYS = list(markets.TF_LABELS)          # 1W 1D 4h 1h 5m 1m

st.set_page_config(page_title="Crystal Desk", page_icon="◆", layout="wide", initial_sidebar_state="collapsed")

# ---------------------------------------------------------------- theme

st.markdown(f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stApp {{ font-family: 'Inter', system-ui, sans-serif; }}
.stApp {{
  background:
    radial-gradient(1200px 600px at 10% -10%, rgba(103,232,249,0.10), transparent 60%),
    radial-gradient(900px 500px at 95% 0%, rgba(167,139,250,0.12), transparent 60%),
    radial-gradient(800px 600px at 50% 110%, rgba(240,171,252,0.06), transparent 60%),
    {C['bg']};
}}
header[data-testid="stHeader"] {{ background: transparent; height: 0; }}
[data-testid="stSidebar"], [data-testid="collapsedControl"] {{ display: none; }}
.block-container {{ padding-top: 1.1rem; padding-bottom: 2rem; max-width: 1600px; }}

/* brand */
.brand {{ display:flex; align-items:center; gap:.7rem; margin: 0 0 .2rem .2rem; }}
.brand .gem {{ width:30px; height:30px; transform: rotate(45deg); border-radius:7px;
  background: linear-gradient(135deg, {C['aqua']}, {C['amethyst']} 55%, {C['rose']});
  box-shadow: 0 0 22px rgba(103,232,249,.45), inset 0 0 8px rgba(255,255,255,.5); }}
.brand .name {{ font-weight:700; font-size:1.35rem; letter-spacing:.02em;
  background: linear-gradient(90deg, #e6f1ff, {C['aqua']} 45%, {C['amethyst']});
  -webkit-background-clip:text; background-clip:text; color:transparent; }}
.brand .tag {{ font-size:.72rem; color:{C['muted']}; border:1px solid rgba(103,232,249,.25);
  padding:.12rem .5rem; border-radius:999px; margin-left:.3rem; }}

/* the horizontal header bar: Streamlit tabs restyled as a glass nav */
[data-testid="stTabs"] [role="tablist"] {{
  gap: .35rem; padding: .45rem; border-radius: 16px; position: sticky; top: .4rem; z-index: 50;
  background: linear-gradient(180deg, rgba(23,33,70,.72), rgba(12,18,40,.72));
  border: 1px solid rgba(125,211,252,.16); backdrop-filter: blur(14px);
  box-shadow: 0 10px 40px rgba(0,0,0,.35), inset 0 1px 0 rgba(255,255,255,.05);
}}
[data-testid="stTabs"] [role="tablist"] {{ align-items: center; }}
[data-testid="stTabs"] [role="tablist"]::before {{
  content: "Crystal Desk"; font-weight: 700; font-size: 1.2rem; letter-spacing: .02em;
  padding: 0 1.4rem 0 2.6rem; margin-right: .6rem; border-right: 1px solid rgba(125,211,252,.15);
  background:
    linear-gradient(90deg, #e6f1ff, {C['aqua']} 45%, {C['amethyst']}) text,
    no-repeat left center / 1.35rem 1.35rem url("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><defs><linearGradient id='g' x1='0' y1='0' x2='1' y2='1'><stop offset='0' stop-color='%2367e8f9'/><stop offset='.55' stop-color='%23a78bfa'/><stop offset='1' stop-color='%23f0abfc'/></linearGradient></defs><path d='M12 1 23 12 12 23 1 12Z' fill='url(%23g)'/><path d='M12 1 23 12H1Z' fill='white' fill-opacity='.25'/></svg>");
  -webkit-background-clip: text, border-box; background-clip: text, border-box; color: transparent;
  line-height: 2.5rem;
}}
[data-testid="stTabs"] [role="tablist"]::after {{
  content: "SIMULATED · no broker · no real orders"; margin-left: auto; margin-right: .4rem;
  font-size: .72rem; color: {C['muted']}; border: 1px solid rgba(103,232,249,.25);
  padding: .2rem .65rem; border-radius: 999px;
}}
[data-testid="stTabs"] [role="tab"] {{
  height: 2.5rem; padding: 0 1.15rem; border-radius: 11px; color: {C['muted']};
  font-weight: 600; letter-spacing: .01em; background: transparent; border: 1px solid transparent !important;
  display:flex; align-items:center; box-shadow:none;
}}
[data-testid="stTabs"] [role="tab"] p {{ font-weight: 600; font-size: .95rem; }}
[data-testid="stTabs"] [role="tab"]:hover {{ color: #e6f1ff; background: rgba(103,232,249,.06); }}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {{
  color: #04111f !important;
  background: linear-gradient(135deg, {C['aqua']}, {C['amethyst']}) !important;
  box-shadow: 0 0 18px rgba(103,232,249,.35);
}}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] p {{ color: #04111f !important; }}
[data-testid="stTabs"] [role="tabpanel"] {{ padding-top: 1rem; }}

/* glass panels */
[data-testid="stVerticalBlockBorderWrapper"] {{
  background: {C['panel']}; border: 1px solid rgba(125,211,252,.12) !important; border-radius: 16px;
  backdrop-filter: blur(10px);
}}
[data-testid="stExpander"] details {{ background: rgba(17,25,54,.45); border: 1px solid rgba(125,211,252,.12);
  border-radius: 14px; }}
[data-testid="stMetric"] {{ background: rgba(17,25,54,.55); border: 1px solid rgba(125,211,252,.12);
  border-radius: 14px; padding: .7rem .9rem; }}
[data-testid="stMetricLabel"] {{ color: {C['muted']}; }}

.stButton > button[kind="primary"] {{
  background: linear-gradient(135deg, {C['aqua']}, {C['amethyst']}); color: #04111f; border: 0; font-weight: 700;
}}
.pairhead {{ display:flex; align-items:baseline; gap:1rem; margin:.1rem 0 .6rem; }}
.pairhead .sym {{ font-size:1.6rem; font-weight:700; color:#f1f7ff; }}
.pairhead .px {{ font-size:1.35rem; font-weight:600; color:{C['aqua']}; font-variant-numeric: tabular-nums; }}
.chip {{ font-size:.8rem; padding:.15rem .55rem; border-radius:999px; border:1px solid rgba(255,255,255,.08); }}
.up {{ color:{C['up']}; background: rgba(52,211,153,.08); }}
.down {{ color:{C['down']}; background: rgba(251,113,133,.08); }}
.muted {{ color:{C['muted']}; font-size:.82rem; }}
</style>
""", unsafe_allow_html=True)


# ---------------------------------------------------------------- shared helpers

@st.cache_data(ttl=300, show_spinner=False)
def overview(category):
    return markets.overview(category)


@st.cache_data(ttl=40, show_spinner=False)
def ohlc(inst_id, tf="1D"):
    got, err = markets.ohlc([inst_id], tf)
    return got.get(inst_id), err.get(inst_id)


@st.cache_data(ttl=40, show_spinner=False)
def pair_signals(inst_id, tf="1D", levels_key=None):
    df, _ = ohlc(inst_id, tf)
    return market_signal.events(df, tf) if df is not None else []


LEVELS_KEY = (CFG["stop_atr"], CFG["target_atr"])


def quote(inst_id):
    """Last price and 1-, 7- and 30-day change of one pair, from its daily candles."""
    df, _ = ohlc(inst_id, "1D")
    if df is None or df.empty:
        return None
    c = df["close"].dropna()

    def chg(days):
        past = c[c.index <= c.index[-1] - pd.Timedelta(days=days)]
        return c.iloc[-1] / past.iloc[-1] - 1 if len(past) else None
    return {"last": float(c.iloc[-1]), "1d": chg(1), "7d": chg(7), "30d": chg(30)}


@st.cache_data(ttl=120, show_spinner=False)
def scan_signals(cats, tf, levels_key=None):
    """Signal history of every pair in `cats`: one batched download, then the events of each pair."""
    ids = [i.id for c in cats for i in markets.CATEGORIES[c]]
    got, _ = markets.ohlc(ids, tf)
    return {k: market_signal.events(v, tf) for k, v in got.items()}


def account():
    return PaperAccount(fractional=markets.is_market)


def load_run(slug):
    d = RUNS / slug
    if not (d / "meta.json").exists():
        return None
    return {"meta": json.loads((d / "meta.json").read_text(encoding="utf-8")),
            "positions": pd.read_csv(d / "positions.csv", index_col=0) if (d / "positions.csv").exists() else None}


def target_weights(run):
    pos = run["positions"] if run else None
    if pos is None or "weight" not in pos.columns:
        return {}
    return {str(t): float(w) for t, w in pos["weight"].dropna().items()}


def fmt_px(x):
    if x is None or pd.isna(x):
        return "—"
    return f"{x:,.2f}" if x >= 100 else f"{x:,.4f}" if x >= 1 else f"{x:.6g}"


def fmt_chg(x):
    if x is None or pd.isna(x):
        return "—"
    return f"{x:+.2%}"


def chip(x, label=""):
    if x is None or pd.isna(x):
        return f'<span class="chip muted">{label} —</span>'
    return f'<span class="chip {"up" if x >= 0 else "down"}">{label} {x:+.2%}</span>'


# ---------------------------------------------------------------- updates (desktop app)

def update_banner():
    info = updater.latest()
    if not info or not info["newer"]:
        return
    if not st.session_state.get(f"notified_{info['tag']}"):
        st.session_state[f"notified_{info['tag']}"] = True
        alerts.desktop_notify("Update available", f"Version {info['version']} is out (you have {updater.__version__}).")
    desktop = updater.is_desktop_install()
    if desktop and CFG["auto_update"] and not st.session_state.get("auto_update_started"):
        st.session_state["auto_update_started"] = True
        try:
            st.info(updater.install(info), icon="◆")
            return
        except Exception as e:
            st.warning(f"Automatic update failed: {e}")
    with st.container(border=True):
        a, b = st.columns([5, 1], vertical_alignment="center")
        a.markdown(f"**◆ Version {info['version']} is available** · you have {updater.__version__}")
        if desktop:
            if b.button("Update now", type="primary", width="stretch"):
                try:
                    st.info(updater.install(info))
                except Exception as e:
                    st.error(str(e))
        else:
            b.caption("Run `git pull` to update this copy.")


update_banner()

# ---------------------------------------------------------------- alert poller: toasts + browser notifications

def _notify_html(title, body):
    return f"""<script>
const N = (window.parent && window.parent.Notification) || window.Notification;
if (N && N.permission === 'granted') {{ new N({json.dumps(title)}, {{ body: {json.dumps(body)} }}); }}
</script>"""


@st.fragment(run_every="30s")
def alert_poller():
    log = alerts.read_alerts()
    seen = st.session_state.setdefault("alerts_seen", len(log))
    new = [e for e in log[seen:] if e["event"] != "ERROR"]
    st.session_state["alerts_seen"] = len(log)
    if new:
        for e in new[-5:]:
            st.toast(f"**{e['event']}** {e['ticker']} · {e['signal']}", icon="◆")
        body = "; ".join(f"{e['event']} {e['ticker']}" for e in new[:6]) + (" …" if len(new) > 6 else "")
        st.iframe(_notify_html(f"Crystal Desk · {len(new)} new signal{'s' if len(new) > 1 else ''}", body), height=1)


alert_poller()

tab_mk, tab_sg, tab_pf, tab_al, tab_sig, tab_risk = st.tabs(
    ["◆  Markets", "Signals", "Portfolio", "Alerts", "Market data", "Settings"], key="nav", on_change="rerun")
# only the open tab runs: the others cost nothing until you click them

# ---------------------------------------------------------------- Markets: all pairs by category + TradingView chart

with tab_mk:
    if tab_mk.open:
        if "pair" not in st.session_state:
            st.session_state["pair"] = "BTCUSDT"
        left, right = st.columns([1.05, 3], gap="medium")

        with right:
            @st.fragment(run_every=f"{int(CFG['refresh_minutes']) * 60}s")
            def chart_panel():
                inst = markets.BY_ID[st.session_state["pair"]]
                row = quote(inst.id)
                st.markdown(
                    f'<div class="pairhead"><span class="sym">{inst.label}</span>'
                f'<span class="px">{fmt_px(None if row is None else row["last"])}</span>'
                f'{chip(None if row is None else row["1d"], "24h")}{chip(None if row is None else row["7d"], "7d")}'
                f'{chip(None if row is None else row["30d"], "30d")}'
                f'<span class="muted">{inst.category} · {"Deriv" if inst.source == "deriv" else "Yahoo Finance" if inst.source == "yahoo" else "USDT perpetual"}'
                f' · refreshes every {int(CFG["refresh_minutes"])} min</span></div>',
                    unsafe_allow_html=True)
                tv = charts.tv_symbol(inst)
                c1, c2 = st.columns([1.2, 2])
                modes = (["Signals chart", "TradingView Advanced"] if tv else ["Signals chart"])
                mode = c1.segmented_control("Chart", modes, default=CFG["chart"] if CFG["chart"] in modes else modes[0],
                                            label_visibility="collapsed", key="chart_mode")
                tf = c2.segmented_control("Timeframe", TF_KEYS, default=CFG["timeframe"], key="chart_tf",
                                          format_func=lambda k: {"1W": "W", "1D": "D"}.get(k, k),
                                          label_visibility="collapsed") or CFG["timeframe"]
                with st.container(border=True):
                    if mode == "TradingView Advanced" and tv:
                        st.iframe(charts.tradingview_widget(tv, height=540, interval=charts.TV_INTERVAL[tf]), height=548)
                    else:
                        df, err = ohlc(inst.id, tf)
                        if df is None or df.empty:
                            st.warning(f"No {markets.TF_LABELS[tf].lower()} candles for {inst.label}: {err or 'unknown error'}")
                        else:
                            st.iframe(charts.lightweight_chart(df, 540, inst.label, pair_signals(inst.id, tf, LEVELS_KEY), tf),
                                      height=548)
                            st.caption("Trend signal markers with their times. Arrows: ⏮ oldest, ◀ older, ▶ newer, ⏭ newest "
                                   "(or the keyboard arrows). The selected signal shows its entry, stop loss and target.")
                return row

            row = chart_panel()
            inst = markets.BY_ID[st.session_state["pair"]]

            with st.container(border=True):
                acct = account()
                if not acct.exists:
                    st.markdown("**Quick trade** · open a simulated account on the Portfolio tab first.")
                else:
                    a, b, c, d = st.columns([1.3, 1, 1, 2.2], vertical_alignment="bottom")
                    usd = a.number_input("Amount (USD)", 10.0, 1e9, 1000.0, 100.0, key="qt_usd")
                    last = None if row is None else row["last"]
                    held = acct.state["positions"].get(inst.id, 0)
                    prices = {inst.id: last} if last else {}
                    for btn, sign, col in (("Buy", 1, b), ("Sell", -1, c)):
                        if col.button(btn, key=f"qt_{btn}", type="primary" if sign > 0 else "secondary",
                                      width="stretch", disabled=not last):
                            try:
                                o = acct.order(inst.id, sign * usd, prices)
                                st.toast(f"{o['side']} {o['shares']:g} {inst.label} @ {fmt_px(o['price'])} (simulated)")
                            except RiskLimitError as e:
                                st.error(str(e))
                            held = acct.state["positions"].get(inst.id, 0)
                    d.markdown(f'<span class="muted">Position: <b>{held:g}</b> units'
                           f'{f" · ${held * last:,.0f}" if last else ""} · simulated fill at the last close</span>',
                               unsafe_allow_html=True)

        with left:
            with st.container(border=True, height=760):
                q = st.text_input("Search", placeholder="Search pairs…", label_visibility="collapsed")
                sel = st.session_state.setdefault("pair_sel", {})
                for ci, (cat, insts) in enumerate(markets.CATEGORIES.items()):
                    shown = [i.id for i in insts if not q or q.lower() in i.label.lower() or q.lower() in i.id.lower()]
                    if not shown:
                        continue
                    exp = st.expander(f"{cat}  ·  {len(insts)}", expanded=bool(q) or ci == 0
                                      or markets.BY_ID[st.session_state["pair"]].category == cat,
                                      key=f"exp_{ci}_{bool(q)}", on_change="rerun")
                    with exp:
                        if not exp.open:
                            continue                      # a closed category loads nothing
                        with st.spinner("Loading prices…"):
                            ov, _ = overview(cat)
                        ov = ov[ov["id"].isin(shown)].reset_index(drop=True)
                        table = ov[["pair", "last", "1d"]].rename(columns={"pair": "Pair", "last": "Last", "1d": "24h"})
                        styled = (table.style
                                  .format({"Last": fmt_px, "24h": fmt_chg})
                                  .map(lambda v: "" if v is None or pd.isna(v) else
                                       f"color: {C['up'] if v >= 0 else C['down']}", subset=["24h"]))
                        ev = st.dataframe(styled, hide_index=True, width="stretch", on_select="rerun",
                                          selection_mode="single-row", key=f"tbl_{ci}",
                                          height=min(36 * len(table) + 40, 420))
                        rows = list(ev.selection.rows) if ev is not None else []
                        if rows != sel.get(cat, []):
                            sel[cat] = rows
                            if rows:
                                st.session_state["pair"] = ov.loc[rows[0], "id"]
                                st.rerun()

# ---------------------------------------------------------------- Signals: every buy and sell signal with its levels

with tab_sg:
    if tab_sg.open:
        f1, f0, f2, f3 = st.columns([3, 1, 1.1, 1.1])
        cats = f1.multiselect("Categories", list(markets.CATEGORIES), default=list(markets.CATEGORIES)[:7])
        sig_tf = f0.selectbox("Timeframe", TF_KEYS, index=TF_KEYS.index(CFG["timeframe"]),
                              format_func=lambda k: markets.TF_LABELS[k])
        windows = [1, 3, 7, 30, 90, 365]
        days = f2.selectbox("Window", windows, index=windows.index(CFG["signals_window_days"])
                            if CFG["signals_window_days"] in windows else 3,
                            format_func=lambda d: f"last {d} day{'s' if d > 1 else ''}")
        sides = f3.multiselect("Side", ["BUY", "SELL"], default=["BUY", "SELL"])
        st.caption(f"Trend signals on {markets.TF_LABELS[sig_tf].lower()} candles. Entry is the close of the signal candle; "
               f"stop loss is {CFG['stop_atr']:g}× ATR({market_signal.ATR_DAYS}) away and the target "
               f"{CFG['target_atr']:g}× ATR (change them in Settings). Live rows were detected by the alert watcher "
               "at the time shown. Times are UTC.")
        rows = []
        since = pd.Timestamp.today().normalize() - pd.Timedelta(days=days)
        with st.spinner("Scanning the pairs…"):
            all_ev = scan_signals(tuple(cats), sig_tf, LEVELS_KEY)
            for cat in cats:
                for inst in markets.CATEGORIES[cat]:
                    evs = all_ev.get(inst.id, [])
                    trade = [e for e in evs if e["side"] in ("BUY", "SELL")]
                    last_any = evs[-1] if evs else None
                    for e in trade:
                        if e["time"] < since or e["side"] not in sides:
                            continue
                        active = e is trade[-1] and last_any is e
                        rows.append({"Time": e["time"].strftime("%Y-%m-%d" if sig_tf in ("1D", "1W") else "%Y-%m-%d %H:%M"),
                                     "Pair": inst.label,
                                     "Category": cat, "Signal": e["side"], "Entry": e["entry"],
                                     "Target": e["target"], "Stop loss": e["stop"],
                                     "Status": "active" if active else "closed", "Source": "chart", "_id": inst.id,
                                     "_t": e["time"]})
        for e in alerts.read_alerts():
            if e.get("side") in sides and e["time"] >= since.isoformat() and (
                    not markets.is_market(e["ticker"]) or markets.BY_ID[e["ticker"]].category in cats):
                rows.append({"Time": e["time"].replace("T", " "), "Pair": markets.BY_ID[e["ticker"]].label
                             if markets.is_market(e["ticker"]) else e["ticker"], "Category": e["signal"],
                             "Signal": e["side"], "Entry": e.get("entry"), "Target": e.get("target"),
                             "Stop loss": e.get("stop"), "Status": "live", "Source": "alert", "_id": e["ticker"],
                             "_t": pd.Timestamp(e["time"])})
        if not rows:
            st.info("No signals in this window.")
        else:
            sig_df = pd.DataFrame(rows).sort_values("_t", ascending=False).reset_index(drop=True)
            c = st.columns(4)
            c[0].metric("Signals", len(sig_df))
            c[1].metric("Buy", int((sig_df["Signal"] == "BUY").sum()))
            c[2].metric("Sell", int((sig_df["Signal"] == "SELL").sum()))
            c[3].metric("Active", int(sig_df["Status"].isin(["active", "live"]).sum()))
            show = sig_df.drop(columns=["_id", "_t"])
            styled = (show.style
                      .format({"Entry": fmt_px, "Target": fmt_px, "Stop loss": fmt_px})
                      .map(lambda v: f"color: {C['up'] if v == 'BUY' else C['down']}; font-weight: 700", subset=["Signal"])
                      .map(lambda v: f"color: {C['aqua']}" if v in ("active", "live") else f"color: {C['muted']}",
                           subset=["Status"]))
            ev = st.dataframe(styled, hide_index=True, width="stretch", height=620, on_select="rerun",
                              selection_mode="single-row", key="sig_table")
            picked = list(ev.selection.rows) if ev is not None else []
            if picked and markets.is_market(sig_df.loc[picked[0], "_id"]):
                pid = sig_df.loc[picked[0], "_id"]
                if st.session_state.get("pair") != pid:
                    st.session_state["pair"] = pid
                    st.toast(f"{markets.BY_ID[pid].label} is now open on the Markets tab")

# ---------------------------------------------------------------- Portfolio

with tab_pf:
    if tab_pf.open:
        acct = account()
        if not acct.exists:
            with st.container(border=True):
                st.subheader("Open a simulated account")
                cap = st.number_input("Starting capital ($)", 1000.0, 1e9, 100000.0, 1000.0)
                if st.button("Open account", type="primary"):
                    acct.open(cap)
                    st.rerun()
        else:
            # what can be followed: the repo's weight-producing strategies and the trend signal per market group
            options = [("strategy", s.slug, f"{s.name}  ·  {s.family}") for s in STRATEGIES if s.tradable]
            options += [("markets", c, f"Trend  ·  {c}") for c in list(markets.CATEGORIES) + ["All markets"]]
            choice = st.selectbox("Signal to follow", options, format_func=lambda o: o[2], key="pf_choice")
            kind, key, _ = choice
            slug = key if kind == "strategy" else market_signal.slug_for(key)

            if st.button("Get today's signal"):
                with st.spinner("Computing today's target weights (can take a few minutes)…"):
                    try:
                        if kind == "strategy":
                            p = subprocess.run([sys.executable, str(APP / "runner.py"), key], cwd=str(ROOT),
                                               capture_output=True, text=True, timeout=TIMEOUT,
                                               env=dict(os.environ, PYTHONIOENCODING="utf-8"))
                            if p.returncode != 0:
                                st.error(p.stdout.strip().splitlines()[-1] if p.stdout.strip() else p.stderr[-500:])
                        else:
                            m = market_signal.run(key)
                            if m["errors"]:
                                st.warning("No prices for: " + ", ".join(m["errors"]))
                    except subprocess.TimeoutExpired:
                        st.error(f"Stopped after {TIMEOUT} s.")
                st.session_state.pop("prices", None)
            run = load_run(slug)
            targets = target_weights(run)

            held = list(acct.state["positions"])
            need = sorted(set(held) | set(targets))
            c0, _ = st.columns([1, 5])
            if c0.button("Refresh prices"):
                st.session_state.pop("prices", None)
            if "prices" not in st.session_state or not set(need) <= set(st.session_state["prices"]):
                try:
                    with st.spinner("Loading prices…"):
                        st.session_state["prices"] = px_mod.latest(need)
                except Exception as e:
                    st.warning(f"Could not load prices ({e}). Using the last known prices.")
                    st.session_state["prices"] = {}
            prices = {**acct.state["last_prices"], **st.session_state["prices"]}

            try:
                eq = acct.equity(prices)
                c = st.columns(4)
                c[0].metric("Equity", f"${eq:,.0f}", f"{eq / acct.state['start_capital'] - 1:+.2%} since start")
                c[1].metric("Cash", f"${acct.state['cash']:,.0f}")
                c[2].metric("Today", f"{-acct.daily_loss(prices):+.2%}")
                c[3].metric("Following", acct.state.get("strategy") or "nothing")
            except KeyError as e:
                st.error(f"Missing price: {e}")

            with st.container(border=True):
                if run is None or not targets:
                    st.info("Press Get today's signal to compute the target weights.")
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
                            acct.rebalance(targets, prices, strategy=slug)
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
                fig = go.Figure(go.Scatter(x=marks["time"], y=marks["equity"], mode="lines", line=dict(color=C["aqua"], width=2),
                                           fill="tozeroy", fillcolor="rgba(103,232,249,0.08)"))
                fig.update_layout(height=260, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="equity $",
                                  paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                  font=dict(color=C["muted"]), xaxis=dict(gridcolor=C["grid"]), yaxis=dict(gridcolor=C["grid"]))
                st.plotly_chart(fig, width="stretch")
            if acct.state["trades"]:
                st.subheader("Trade log")
                st.dataframe(pd.DataFrame(acct.state["trades"]).iloc[::-1], width="stretch")

# ---------------------------------------------------------------- Alerts

with tab_al:
    if tab_al.open:
        cfg = alerts.load_config()
        options = [("strategy", s.slug, f"{s.name}  ·  {s.family}") for s in STRATEGIES if s.tradable]
        options += [("markets", c, f"Trend  ·  {c}") for c in list(markets.CATEGORIES) + ["All markets"]]
        by_pair = {(k, v): lbl for k, v, lbl in options}
        left, right = st.columns([1.1, 2], gap="medium")
        with left:
            with st.container(border=True):
                st.subheader("Watch")
                st.caption("An alert fires when a watched signal opens, flips or exits a position.")
                chosen = st.multiselect("Signals to watch", list(by_pair), default=[tuple(w) for w in cfg["watched"]
                                        if tuple(w) in by_pair], format_func=lambda k: by_pair[k])
                interval = st.select_slider("Check every", [5, 15, 30, 60, 120, 240, 720, 1440],
                                            value=cfg["interval_minutes"] if cfg["interval_minutes"] in
                                            [5, 15, 30, 60, 120, 240, 720, 1440] else 60,
                                            format_func=lambda m: f"{m} min" if m < 60 else f"{m // 60} h")
                desktop = st.toggle("Desktop notifications", cfg.get("desktop", True))
                new_cfg = {"watched": [list(c) for c in chosen], "interval_minutes": interval, "desktop": desktop}
                if new_cfg != cfg:
                    alerts.save_config(new_cfg)
                    st.toast("Alert settings saved")

                pid = alerts.watcher_pid()
                a, b = st.columns(2)
                if pid:
                    a.success("Watcher running")
                    if b.button("Stop watcher", width="stretch"):
                        alerts.stop_watcher()
                        st.rerun()
                else:
                    a.info("Watcher stopped")
                    if b.button("Start watcher", type="primary", width="stretch", disabled=not chosen):
                        alerts.start_watcher()
                        st.rerun()
                st.caption("The watcher keeps checking in the background, even with this page closed, until you stop it.")
                if st.button("Check now", width="stretch", disabled=not chosen):
                    with st.spinner("Checking the watched signals…"):
                        ev = alerts.check([list(c) for c in chosen])
                    real = [e for e in ev if e["event"] != "ERROR"]
                    st.toast(f"{len(real)} new signal{'s' if len(real) != 1 else ''}")
                stt = alerts.status()
                if stt.get("last_check"):
                    st.caption(f"Last check {stt['last_check']}")

            with st.container(border=True):
                st.markdown("**Browser notifications**")
                st.iframe(f"""
<button onclick="const N=(window.parent&&window.parent.Notification)||window.Notification;
  if(!N){{this.innerText='Not supported in this browser';return;}}
  N.requestPermission().then(p=>{{this.innerText = p==='granted' ? 'Browser notifications on' : 'Blocked in browser settings';}});"
  style="width:100%;height:40px;border:0;border-radius:10px;font:600 14px Inter,system-ui,sans-serif;cursor:pointer;
  color:#04111f;background:linear-gradient(135deg,{C['aqua']},{C['amethyst']})">Enable browser notifications</button>
<script>const N=(window.parent&&window.parent.Notification)||window.Notification;
if(N&&N.permission==='granted'){{document.querySelector('button').innerText='Browser notifications on';}}</script>
<style>html,body{{margin:0;background:transparent}}</style>""", height=44)
                st.caption("Shown while this page is open in a tab.")

        with right:
            log = alerts.read_alerts()
            if not log:
                st.info("No alerts yet. The first check of a signal records where it stands; later checks alert on changes.")
            else:
                df = pd.DataFrame(log).iloc[::-1]
                cols = [c for c in ["time", "event", "ticker", "signal", "weight", "price", "detail"] if c in df.columns]
                colors = {"NEW LONG": C["up"], "FLIP LONG": C["up"], "NEW SHORT": C["down"], "FLIP SHORT": C["down"],
                          "EXIT": C["amethyst"], "ERROR": C["muted"]}
                st.dataframe(df[cols].style.map(lambda v: f"color: {colors.get(v, '')}; font-weight: 600", subset=["event"]),
                             hide_index=True, width="stretch", height=640)

# ---------------------------------------------------------------- Market data (the repo's data bots)

with tab_sig:
    if tab_sig.open:
        st.caption("The data bots read free public sources (FRED, Cboe, CFTC, FINRA, SEC, Yahoo Finance). They need no keys.")
        ua = st.text_input("SEC user agent (your name and email, required by the SEC for the two SEC bots)",
                           os.environ.get("SEC_USER_AGENT", ""))
        for slug_b, desc, needs_sec in BOTS:
            with st.expander(f"{slug_b}  ·  {desc}"):
                f = BOT_OUT / f"{slug_b}.txt"
                disabled = needs_sec and not ua.strip()
                if st.button("Run", key=f"bot_{slug_b}", disabled=disabled):
                    BOT_OUT.mkdir(parents=True, exist_ok=True)
                    env = dict(os.environ, PYTHONIOENCODING="utf-8")
                    if ua.strip():
                        env["SEC_USER_AGENT"] = ua.strip()
                    with st.spinner(f"Running {slug_b}…"):
                        try:
                            p = subprocess.run([sys.executable, str(ROOT / "bots" / slug_b / "bot.py")], cwd=str(ROOT),
                                               capture_output=True, text=True, timeout=TIMEOUT, env=env)
                            f.write_text(p.stdout + ("\n" + p.stderr if p.returncode else ""), encoding="utf-8")
                        except subprocess.TimeoutExpired:
                            f.write_text(f"stopped after {TIMEOUT} s", encoding="utf-8")
                if disabled:
                    st.caption("Enter the SEC user agent above to run this one.")
                if f.exists():
                    st.code(f.read_text(encoding="utf-8"))

# ---------------------------------------------------------------- Settings

with tab_risk:
    if tab_risk.open:
        left, right = st.columns(2, gap="medium")
        with left:
            with st.container(border=True):
                st.subheader("Chart")
                refresh_opts = [1, 2, 5, 10, 15, 30, 60]
                new = {
                    "refresh_minutes": st.select_slider("Refresh the chart and prices every", refresh_opts,
                                                        value=CFG["refresh_minutes"] if CFG["refresh_minutes"] in refresh_opts else 10,
                                                        format_func=lambda m: f"{m} min"),
                    "timeframe": st.selectbox("Default timeframe", TF_KEYS, index=TF_KEYS.index(CFG["timeframe"]),
                                              format_func=lambda k: markets.TF_LABELS[k]),
                    "chart": st.radio("Default chart", ["Signals chart", "TradingView Advanced"], horizontal=True,
                                      index=0 if CFG["chart"] == "Signals chart" else 1),
                }
            with st.container(border=True):
                st.subheader("Signals")
                a, b = st.columns(2)
                new["stop_atr"] = a.number_input("Stop loss distance (× ATR 14)", 0.5, 10.0, float(CFG["stop_atr"]), 0.25)
                new["target_atr"] = b.number_input("Target distance (× ATR 14)", 0.5, 20.0, float(CFG["target_atr"]), 0.25)
                windows = [1, 3, 7, 30, 90, 365]
                new["signals_window_days"] = st.selectbox("Signals tab default window", windows,
                                                          index=windows.index(CFG["signals_window_days"])
                                                          if CFG["signals_window_days"] in windows else 3,
                                                          format_func=lambda d: f"last {d} day{'s' if d > 1 else ''}")
            with st.container(border=True):
                st.subheader("Signal sound")
                a, b = st.columns([1, 2])
                new["sound_enabled"] = a.toggle("Play on new BUY / SELL", bool(CFG["sound_enabled"]))
                new["sound_seconds"] = int(b.slider("Plays for (seconds)", 1, 45, int(CFG["sound_seconds"]),
                                                    disabled=not new["sound_enabled"]))
                if st.button("▶ Test sound", disabled=not new["sound_enabled"]):
                    if not alerts.play_signal_sound(new["sound_seconds"]):
                        st.warning("No sound player was found on this computer.")
            with st.container(border=True):
                st.subheader("Data")
                new["deriv_app_id"] = st.text_input("Deriv app id", str(CFG["deriv_app_id"]),
                                                    help="1089 is Deriv's public id. Register your own at api.deriv.com if you prefer.")
            changed = {k: v for k, v in new.items() if CFG.get(k) != v}
            if changed:
                settings.save(changed)
                st.toast("Settings saved")
                st.rerun()
            if st.button("Reset to defaults"):
                settings.save(settings.DEFAULTS)
                st.rerun()

        with right:
            acct = account()
            with st.container(border=True):
                st.subheader("Risk limits")
                if not acct.exists:
                    st.info("Open a simulated account on the Portfolio tab first.")
                else:
                    lim = acct.limits
                    st.caption("Checked on every simulated trade and rebalance.")
                    newl = Limits(
                        max_gross=st.slider("Max gross exposure (1.0 = no leverage)", 0.1, 1.0, lim.max_gross, 0.05),
                        max_weight=st.slider("Max weight per position", 0.01, 0.5, lim.max_weight, 0.01),
                        allow_short=st.toggle("Allow short positions", lim.allow_short),
                        max_daily_loss=st.slider("Daily loss stop", 0.005, 0.10, lim.max_daily_loss, 0.005, format="%.3f"),
                        cost_bps=st.number_input("Simulated cost (bps per side)", 0.0, 100.0, lim.cost_bps, 0.5),
                    )
                    if newl != lim:
                        acct.set_limits(newl)
                        st.toast("Limits saved")
            with st.container(border=True):
                st.subheader("Updates")
                st.caption(f"Version {updater.__version__} · updates come from the releases of {updater.REPO}")
                auto = st.toggle("Install updates automatically", CFG["auto_update"])
                if auto != CFG["auto_update"]:
                    settings.save({"auto_update": auto})
                    st.rerun()
                if st.button("Check for updates"):
                    info = updater.latest(force=True)
                    if info is None:
                        st.info("No release found yet, or GitHub could not be reached.")
                    elif info["newer"]:
                        st.success(f"Version {info['version']} is available. Use the banner at the top to install it.")
                    else:
                        st.success("You have the latest version.")
