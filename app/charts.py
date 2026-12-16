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


def lightweight_chart(df: pd.DataFrame, height=560, title=""):
    """Candlestick chart from a daily OHLC DataFrame (index = dates)."""
    df = df.dropna().sort_index()
    candles = [{"time": d.strftime("%Y-%m-%d"), "open": float(r.open), "high": float(r.high),
                "low": float(r.low), "close": float(r.close)} for d, r in df.iterrows()]
    ma = df["close"].rolling(20).mean().dropna()
    ma_pts = [{"time": d.strftime("%Y-%m-%d"), "value": float(v)} for d, v in ma.items()]
    js = LWC_JS.read_text(encoding="utf-8")
    c = CRYSTAL
    return f"""
<div id="chart" style="height:{height}px;width:100%;position:relative"></div>
<div style="position:absolute;top:10px;left:14px;font:600 13px Inter,system-ui,sans-serif;color:{c['muted']};z-index:3">
  {title} <span style="color:{c['aqua']}">· D</span> <span style="color:{c['amethyst']}">· MA 20</span></div>
<script>{js}</script>
<script>
const el = document.getElementById('chart');
const chart = LightweightCharts.createChart(el, {{
  autoSize: true,
  layout: {{ background: {{ type: 'solid', color: '{c['bg']}' }}, textColor: '{c['muted']}',
            fontFamily: 'Inter, system-ui, sans-serif' }},
  grid: {{ vertLines: {{ color: '{c['grid']}' }}, horzLines: {{ color: '{c['grid']}' }} }},
  rightPriceScale: {{ borderColor: 'rgba(125,211,252,0.15)' }},
  timeScale: {{ borderColor: 'rgba(125,211,252,0.15)' }},
  crosshair: {{ mode: 0 }},
}});
const s = chart.addSeries(LightweightCharts.CandlestickSeries, {{
  upColor: '{c['up']}', downColor: '{c['down']}', borderVisible: false,
  wickUpColor: '{c['up']}', wickDownColor: '{c['down']}' }});
s.setData({json.dumps(candles)});
const m = chart.addSeries(LightweightCharts.LineSeries, {{ color: '{c['amethyst']}', lineWidth: 2,
  priceLineVisible: false, lastValueVisible: false }});
m.setData({json.dumps(ma_pts)});
chart.timeScale().fitContent();
</script>
<style>html,body{{margin:0;background:{c['bg']};}}</style>
"""
