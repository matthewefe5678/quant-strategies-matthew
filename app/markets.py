"""The extra markets the paper account can trade: crypto perpetuals, Deriv synthetic indices and forex.

All price data is public and needs no account or key:

- crypto (USDT perpetuals): Bybit, then Binance USDT-M futures, then Bitget, whichever answers first
  (some of them block some countries). Prices are daily candles. `1000SHIB` and the like are quoted per
  1000 coins, as on Bybit and Binance; where a feed lists only the single coin the price is scaled by 1000.
- Deriv synthetic indices: Deriv's public WebSocket API (`ticks_history`, daily candles). Symbols are looked up
  by their display name through `active_symbols`, so a renamed code does not break the list. The app id is
  Deriv's public one (1089) unless DERIV_APP_ID is set.
- forex: Yahoo Finance (`EURUSD=X` and so on) through the repo's yfinance loader.

Daily closes are cached for an hour under app/data/cache/markets/.
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

APP = Path(__file__).resolve().parent
ROOT = APP.parent
CACHE = APP / "data" / "cache" / "markets"
TTL_SECONDS = 3600
HISTORY_DAYS = 400
UA = {"User-Agent": "quant-paper-desk/1.0"}


@dataclass(frozen=True)
class Instrument:
    id: str          # the ticker used in the paper account, e.g. BTCUSDT, BOOM1000, EURUSD
    label: str       # what the person sees
    category: str
    source: str      # crypto | deriv | yahoo
    symbol: str      # feed symbol (crypto, yahoo) or Deriv display name


def _crypto(cat, names):
    return [Instrument(f"{n}USDT", f"{n}/USDT", cat, "crypto", f"{n}USDT") for n in names.split()]


_DERIV = [
    ("VOL50", "Volatility 50 Index"), ("VOL75", "Volatility 75 Index"),
    ("BOOM99", "Boom 99 Index"), ("BOOM100", "Boom 100 Index"), ("BOOM150", "Boom 150 Index"),
    ("BOOM500", "Boom 500 Index"), ("BOOM900", "Boom 900 Index"), ("BOOM1000", "Boom 1000 Index"),
    ("CRASH99", "Crash 99 Index"), ("CRASH500", "Crash 500 Index"), ("CRASH1000", "Crash 1000 Index"),
    ("JUMP10", "Jump 10 Index"), ("JUMP25", "Jump 25 Index"), ("JUMP75", "Jump 75 Index"),
]
_FX = ["EUR/USD", "GBP/USD", "AUD/USD", "NZD/USD", "USD/JPY", "USD/CAD", "USD/CHF"]

CATEGORIES = {
    "Large caps": _crypto("Large caps", "BTC ETH BNB XRP LINK SOL AVAX LTC BCH"),
    "Layer 1": _crypto("Layer 1", "ADA ALGO APT ATOM BERA DOT GRAM HBAR ICP INJ KAIA KAS MOVE NEAR SEI SUI TIA TRX "
                                  "VET XLM XTZ"),
    "Layer 2": _crypto("Layer 2", "ARB OP POL STRK IMX LINEA STX ZRO EIGEN WAL FIL GRT PYTH"),
    "DeFi": _crypto("DeFi", "AERO ASTER CAKE CRV DEEP DEXE DYDX ENA JTO JUP LDO MORPHO ONDO PENDLE SKY UNI"),
    "Meme": _crypto("Meme", "DOGE 1000SHIB 1000BONK 1000PEPE BRETT FARTCOIN PENGU PNUT POPCAT PUMP TRUMP TURBO WIF "
                            "1000FLOKI"),
    "AI": _crypto("AI", "FET RENDER GRASS KAITO VIRTUAL JASMY"),
    "Gaming": _crypto("Gaming", "AXS GALA MANA SAND CHZ OG"),
    "Synthetic indices (Deriv)": [Instrument(i, n, "Synthetic indices (Deriv)", "deriv", n) for i, n in _DERIV],
    "Forex": [Instrument(p.replace("/", ""), p, "Forex", "yahoo", p.replace("/", "") + "=X") for p in _FX],
}
ALL = [i for v in CATEGORIES.values() for i in v]
BY_ID = {i.id: i for i in ALL}


def is_market(ticker) -> bool:
    return ticker in BY_ID


# ---------------------------------------------------------------- cache

def _cache_path(inst):
    return CACHE / f"{inst.id}.csv"


def _cached(inst):
    """Cached daily OHLC DataFrame, or None if missing or older than the TTL."""
    p = _cache_path(inst)
    if p.exists() and time.time() - p.stat().st_mtime < TTL_SECONDS:
        return pd.read_csv(p, index_col=0, parse_dates=True)
    return None


def _store(inst, df):
    CACHE.mkdir(parents=True, exist_ok=True)
    df.to_csv(_cache_path(inst), index_label="date")


def _series(rows, scale=1.0):
    """rows: [(ms timestamp, open, high, low, close)] -> daily OHLC DataFrame, oldest first."""
    if not rows:
        raise RuntimeError("no candles")
    df = pd.DataFrame([[float(x) * scale for x in r[1:5]] for r in rows],
                      index=[pd.Timestamp(int(r[0]), unit="ms").normalize() for r in rows],
                      columns=["open", "high", "low", "close"])
    return df[~df.index.duplicated(keep="last")].sort_index()


# ---------------------------------------------------------------- crypto feeds

def _bybit(symbol):
    r = requests.get("https://api.bybit.com/v5/market/kline", headers=UA, timeout=20,
                     params={"category": "linear", "symbol": symbol, "interval": "D", "limit": 1000})
    r.raise_for_status()
    j = r.json()
    if j.get("retCode") != 0:
        raise RuntimeError(f"bybit: {j.get('retMsg')}")
    return _series([k[:5] for k in j["result"]["list"]])


def _binance(symbol):
    r = requests.get("https://fapi.binance.com/fapi/v1/klines", headers=UA, timeout=20,
                     params={"symbol": symbol, "interval": "1d", "limit": 1000})
    r.raise_for_status()
    return _series([k[:5] for k in r.json()])


def _bitget_one(symbol, scale):
    rows, end = [], None
    for _ in range(5):                                   # 5 pages of up to 200 days
        params = {"symbol": symbol, "productType": "USDT-FUTURES", "granularity": "1D", "limit": 200}
        if end:
            params["endTime"] = end
        r = requests.get("https://api.bitget.com/api/v2/mix/market/history-candles", headers=UA, timeout=20,
                         params=params)
        r.raise_for_status()
        j = r.json()
        if j.get("code") != "00000":
            raise RuntimeError(f"bitget: {j.get('msg')}")
        page = j["data"]
        if not page:
            break
        rows += [k[:5] for k in page]
        first = min(int(k[0]) for k in page)
        if end is not None and first >= end:
            break
        end = first - 1
        if len(rows) >= HISTORY_DAYS:
            break
    # the newest candle (today, still open) comes from the live endpoint
    r = requests.get("https://api.bitget.com/api/v2/mix/market/candles", headers=UA, timeout=20,
                     params={"symbol": symbol, "productType": "USDT-FUTURES", "granularity": "1D", "limit": 5})
    if r.ok and r.json().get("code") == "00000":
        rows += [k[:5] for k in r.json()["data"]]
    return _series(rows, scale)


def _bitget(symbol):
    try:
        return _bitget_one(symbol, 1.0)
    except Exception:
        if symbol.startswith("1000"):                   # Bitget lists SHIB, PEPE, FLOKI per single coin
            return _bitget_one(symbol[4:], 1000.0)
        raise


CRYPTO_FEEDS = [("bybit", _bybit), ("binance", _binance), ("bitget", _bitget)]


def _crypto_history(inst):
    errors = []
    for name, fn in CRYPTO_FEEDS:
        try:
            return fn(inst.symbol)
        except Exception as e:
            errors.append(f"{name}: {str(e)[:80]}")
    raise RuntimeError("; ".join(errors))


# ---------------------------------------------------------------- Deriv

DERIV_URL = "wss://ws.derivws.com/websockets/v3?app_id={app_id}"


def _deriv_histories(insts):
    """{id: Series} for Deriv instruments, over one WebSocket connection."""
    import websocket  # websocket-client

    app_id = os.environ.get("DERIV_APP_ID", "1089")
    ws = websocket.create_connection(DERIV_URL.format(app_id=app_id), timeout=30)
    out, errors = {}, {}
    try:
        ws.send(json.dumps({"active_symbols": "brief", "product_type": "basic"}))
        j = json.loads(ws.recv())
        if "error" in j:
            raise RuntimeError(f"deriv: {j['error'].get('message')}")
        by_name = {s["display_name"].strip().lower(): s["symbol"] for s in j["active_symbols"]}
        for inst in insts:
            code = by_name.get(inst.symbol.lower())
            if code is None:
                errors[inst.id] = f"Deriv does not list '{inst.symbol}' right now"
                continue
            ws.send(json.dumps({"ticks_history": code, "style": "candles", "granularity": 86400,
                                "count": HISTORY_DAYS, "end": "latest"}))
            j = json.loads(ws.recv())
            if "error" in j:
                errors[inst.id] = j["error"].get("message")
                continue
            out[inst.id] = _series([(c["epoch"] * 1000, c["open"], c["high"], c["low"], c["close"])
                                    for c in j.get("candles", [])])
    finally:
        ws.close()
    return out, errors


# ---------------------------------------------------------------- Yahoo forex

def _yahoo_histories(insts):
    if str(ROOT / "strategies") not in sys.path:
        sys.path.insert(0, str(ROOT / "strategies"))
    from _lib import data

    syms = {i.symbol: i for i in insts}
    d = data.prices(list(syms), (date.today() - timedelta(days=HISTORY_DAYS + 30)).isoformat(), ohlcv=True)
    out = {}
    for c in d["close"].columns:
        if c in syms and d["close"][c].notna().any():
            out[syms[c].id] = pd.DataFrame({f: d[f][c] for f in ("open", "high", "low", "close")}).dropna()
    errors = {i.id: "no data from Yahoo Finance" for i in insts if i.id not in out}
    return out, errors


# ---------------------------------------------------------------- public API

def ohlc(ids, use_cache=True):
    """Daily OHLC for market ids. Returns ({id: DataFrame open/high/low/close}, {id: error})."""
    insts = [BY_ID[i] for i in dict.fromkeys(ids) if i in BY_ID]
    got, errors = {}, {}
    todo = []
    for inst in insts:
        s = _cached(inst) if use_cache else None
        if s is not None:
            got[inst.id] = s
        else:
            todo.append(inst)

    crypto = [i for i in todo if i.source == "crypto"]
    if crypto:
        def one(inst):
            try:
                return inst, _crypto_history(inst), None
            except Exception as e:
                return inst, None, str(e)
        with ThreadPoolExecutor(max_workers=8) as ex:
            for inst, s, err in ex.map(one, crypto):
                if s is not None:
                    got[inst.id] = s
                else:
                    errors[inst.id] = err

    for source, fn in (("deriv", _deriv_histories), ("yahoo", _yahoo_histories)):
        group = [i for i in todo if i.source == source]
        if group:
            try:
                s_map, errs = fn(group)
                got.update(s_map)
                errors.update(errs)
            except Exception as e:
                errors.update({i.id: str(e)[:200] for i in group})

    for inst in todo:
        if inst.id in got:
            _store(inst, got[inst.id])
    return got, errors


def histories(ids, use_cache=True):
    """Daily closes for market ids. Returns (DataFrame dates x ids, {id: error})."""
    got, errors = ohlc(ids, use_cache)
    df = pd.DataFrame({k: v["close"] for k, v in got.items()}).sort_index() if got else pd.DataFrame()
    return df, errors


def latest(ids) -> dict:
    df, _ = histories(ids)
    if df.empty:
        return {}
    last = df.ffill().iloc[-1]
    return {k: float(v) for k, v in last.items() if v == v and v > 0}


def overview(category):
    """Table for the Markets tab: last close and 1-, 7- and 30-day change. Returns (DataFrame, errors)."""
    insts = CATEGORIES[category]
    df, errors = histories([i.id for i in insts])
    rows = []
    for i in insts:
        s = df[i.id].dropna() if i.id in df else pd.Series(dtype=float)
        def chg(days):
            if len(s) < 2:
                return None
            past = s[s.index <= s.index[-1] - pd.Timedelta(days=days)]
            return s.iloc[-1] / past.iloc[-1] - 1 if len(past) else None
        rows.append({"pair": i.label, "id": i.id, "last": s.iloc[-1] if len(s) else None,
                     "1d": chg(1), "7d": chg(7), "30d": chg(30), "status": errors.get(i.id, "ok")})
    return pd.DataFrame(rows), errors
