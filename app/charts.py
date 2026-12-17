"""TradingView charts for the dashboard.

- `tradingview_widget`: TradingView's free Advanced Chart widget, loaded in your browser from tradingview.com.
  Used for crypto (Bybit perpetuals) and forex (FX feed).
- `lightweight_chart`: TradingView's open-source Lightweight Charts library (Apache-2.0, vendored in
  app/static/lightweight-charts, checksum-verified from the official npm package) drawn with the app's own
  candles. Used for the Deriv synthetic indices, which the widget does not reliably carry, and available for any pair.
"""
import json
from pathlib import Path

import pandas as pd

LWC_JS = Path(__file__).resolve().parent / "static" / "lightweight-charts" / "lightweight-charts.standalone.production.js"

CRYSTAL = {
    "bg": "#070b1a", "panel": "rgba(17, 25, 54, 0.55)", "grid": "rgba(125, 211, 252, 0.06)",
    "text": "#cfe3ff", "muted": "#7f93b8", "aqua": "#67e8f9", "amethyst": "#a78bfa",
    "rose": "#f0abfc", "up": "#34d399", "down": "#fb7185",
}


def tv_symbol(inst):
    """TradingView symbol for an instrument, or None if the widget should not be used."""
    if inst.source == "crypto":
        return f"BYBIT:{inst.symbol}.P"
    if inst.source == "yahoo":
        return f"FX:{inst.id}"
    return None


TV_INTERVAL = {"1W": "W", "1D": "D", "4h": "240", "1h": "60", "5m": "5", "1m": "1"}


def tradingview_widget(symbol, height=560, interval="D"):
    cfg = {
        "autosize": True, "symbol": symbol, "interval": interval, "timezone": "Etc/UTC", "theme": "dark",
        "style": "1", "locale": "en", "backgroundColor": CRYSTAL["bg"], "gridColor": CRYSTAL["grid"],
        "allow_symbol_change": False, "hide_side_toolbar": False, "withdateranges": True,
        "save_image": False, "support_host": "https://www.tradingview.com",
    }
    return f"""
<div class="tradingview-widget-container" style="height:{height}px;width:100%">
  <div class="tradingview-widget-container__widget" style="height:100%;width:100%"></div>
  <script type="text/javascript" src="https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js" async>
  {json.dumps(cfg)}
  </script>
</div>
<style>html,body{{margin:0;background:{CRYSTAL['bg']};}}</style>
"""


def _t(ts, intraday):
    ts = pd.Timestamp(ts)
    return int(ts.timestamp()) if intraday else ts.strftime("%Y-%m-%d")


def lightweight_chart(df: pd.DataFrame, height=560, title="", signals=None, tf="1D"):
    """Candlestick chart from a daily OHLC DataFrame (index = dates), with optional signal markers.

    signals: list of {time, side (BUY/SELL/EXIT), entry, stop, target}. Buy and sell signals get a marker with
    their date (exits a small dot); the arrows in the chart's corner (or the keyboard arrows) jump between the
    buy and sell signals: |< oldest, < older,
    > newer, >| newest. The selected signal's entry, stop loss and target are drawn as price lines.
    """
    df = df.dropna().sort_index()
    intraday = tf not in ("1D", "1W")
    candles = [{"time": _t(d, intraday), "open": float(r.open), "high": float(r.high),
                "low": float(r.low), "close": float(r.close)} for d, r in df.iterrows()]
    ma = df["close"].rolling(20).mean().dropna()
    ma_pts = [{"time": _t(d, intraday), "value": float(v)} for d, v in ma.items()]
    sigs = [{"time": _t(e["time"], intraday), "side": e["side"], "entry": e["entry"],
             "stop": e.get("stop"), "target": e.get("target")} for e in (signals or [])]
    js = LWC_JS.read_text(encoding="utf-8")
    c = CRYSTAL
    return f"""
<div id="wrap" style="position:relative;height:{height}px;width:100%">
<div id="chart" style="position:absolute;inset:0"></div>
<div style="position:absolute;top:10px;left:14px;font:600 13px Inter,system-ui,sans-serif;color:{c['muted']};z-index:3">
  {title} <span style="color:{c['aqua']}">· {tf}</span> <span style="color:{c['amethyst']}">· MA 20</span></div>
<div id="nav" style="position:absolute;top:8px;right:76px;z-index:4;display:flex;align-items:center;gap:6px;
  font:600 12px Inter,system-ui,sans-serif;color:{c['text']};background:rgba(17,25,54,.8);
  border:1px solid rgba(125,211,252,.18);border-radius:12px;padding:4px 6px;backdrop-filter:blur(8px)">
  <button data-go="first" title="Oldest signal">&#x23EE;</button>
  <button data-go="prev" title="Older signal">&#x25C0;</button>
  <span id="lbl" style="min-width:250px;text-align:center"></span>
  <button data-go="next" title="Newer signal">&#x25B6;</button>
  <button data-go="last" title="Newest signal">&#x23ED;</button>
</div>
</div>
<script>{js}</script>
<script>
const C = {json.dumps(c)};
const SIGS = {json.dumps(sigs)};
const el = document.getElementById('chart');
const chart = LightweightCharts.createChart(el, {{
  autoSize: true,
  layout: {{ background: {{ type: 'solid', color: C.bg }}, textColor: C.muted, fontFamily: 'Inter, system-ui, sans-serif' }},
  grid: {{ vertLines: {{ color: C.grid }}, horzLines: {{ color: C.grid }} }},
  rightPriceScale: {{ borderColor: 'rgba(125,211,252,0.15)' }},
  timeScale: {{ borderColor: 'rgba(125,211,252,0.15)', timeVisible: {str(intraday).lower()}, secondsVisible: false }},
  crosshair: {{ mode: 0 }},
}});
const s = chart.addSeries(LightweightCharts.CandlestickSeries, {{
  upColor: C.up, downColor: C.down, borderVisible: false, wickUpColor: C.up, wickDownColor: C.down }});
const DATA = {json.dumps(candles)};
s.setData(DATA);
const m = chart.addSeries(LightweightCharts.LineSeries, {{ color: C.amethyst, lineWidth: 2,
  priceLineVisible: false, lastValueVisible: false }});
m.setData({json.dumps(ma_pts)});

const asDate = t => typeof t === 'number' ? new Date(t * 1000) : new Date(t + 'T00:00:00Z');
const INTRA = typeof (SIGS[0] || {{}}).time === 'number';
const fmtDate = t => INTRA
  ? asDate(t).toLocaleString('en-GB', {{ day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit', timeZone: 'UTC' }}) + ' UTC'
  : asDate(t).toLocaleDateString('en-GB', {{ day: 'numeric', month: 'short', year: '2-digit', timeZone: 'UTC' }});
const fmt = v => v == null ? '—' : (v >= 100 ? v.toLocaleString(undefined, {{maximumFractionDigits: 2}}) : v >= 1 ? v.toFixed(4) : v.toPrecision(4));
const shortDate = t => INTRA
  ? asDate(t).toLocaleTimeString('en-GB', {{ hour: '2-digit', minute: '2-digit', timeZone: 'UTC' }})
  : asDate(t).toLocaleDateString('en-GB', {{ day: 'numeric', month: 'short', timeZone: 'UTC' }});
const NAV = SIGS.filter(g => g.side !== 'EXIT');          // the arrows move between buy and sell signals
const mk = SIGS.length && LightweightCharts.createSeriesMarkers ? LightweightCharts.createSeriesMarkers(s, []) : null;
function drawMarkers(sel) {{
  if (!mk) return;
  mk.setMarkers(SIGS.map(g => {{
    const on = sel && g.time === sel.time;
    if (g.side === 'EXIT') return {{ time: g.time, position: 'aboveBar', color: 'rgba(167,139,250,.55)', shape: 'circle', size: 0.5 }};
    const buy = g.side === 'BUY';
    return {{ time: g.time, position: buy ? 'belowBar' : 'aboveBar', color: buy ? C.up : C.down,
      shape: buy ? 'arrowUp' : 'arrowDown', size: on ? 2 : 1,
      text: on ? `${{g.side}} · ${{fmtDate(g.time)}}` : (NAV.length <= 25 ? `${{g.side}} ${{shortDate(g.time)}}` : '') }};
  }}));
}}
let lines = [];
const idxOf = {{}}; DATA.forEach((d, i) => idxOf[d.time] = i);
const nav = document.getElementById('nav'), lbl = document.getElementById('lbl');
nav.querySelectorAll('button').forEach(b => Object.assign(b.style, {{ background: 'transparent', color: C.aqua,
  border: '1px solid rgba(125,211,252,.18)', borderRadius: '8px', width: '28px', height: '24px', cursor: 'pointer' }}));
let cur = NAV.length - 1;
function show(i, move) {{
  if (!NAV.length) {{ lbl.textContent = 'no buy or sell signals yet'; drawMarkers(null); return; }}
  cur = Math.max(0, Math.min(NAV.length - 1, i));
  const g = NAV[cur];
  drawMarkers(g);
  lines.forEach(l => s.removePriceLine(l)); lines = [];
  const col = g.side === 'BUY' ? C.up : C.down;
  lines.push(s.createPriceLine({{ price: g.entry, color: col, lineWidth: 1, lineStyle: 0, axisLabelVisible: true, title: g.side + ' entry' }}));
  if (g.stop != null) lines.push(s.createPriceLine({{ price: g.stop, color: C.down, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: 'stop' }}));
  if (g.target != null) lines.push(s.createPriceLine({{ price: g.target, color: C.up, lineWidth: 1, lineStyle: 2, axisLabelVisible: true, title: 'target' }}));
  lbl.innerHTML = `<span style="color:${{col}}">${{g.side}}</span> · ${{fmtDate(g.time)}} · ${{fmt(g.entry)}} · ${{cur + 1}}/${{NAV.length}}`;
  if (move) {{
    const k = idxOf[g.time] ?? DATA.length - 1;
    chart.timeScale().setVisibleLogicalRange({{ from: k - 45, to: Math.min(k + 45, DATA.length + 5) }});
  }}
}}
nav.addEventListener('click', e => {{
  const go = e.target.closest('button')?.dataset.go; if (!go) return;
  show(go === 'first' ? 0 : go === 'last' ? NAV.length - 1 : go === 'prev' ? cur - 1 : cur + 1, true);
}});
document.addEventListener('keydown', e => {{
  if (e.key === 'ArrowLeft') show(e.shiftKey ? 0 : cur - 1, true);
  if (e.key === 'ArrowRight') show(e.shiftKey ? NAV.length - 1 : cur + 1, true);
}});
chart.timeScale().fitContent();
show(cur, false);
</script>
<style>html,body{{margin:0;background:{c['bg']};}}</style>
"""
