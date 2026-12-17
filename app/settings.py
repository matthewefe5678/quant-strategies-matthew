"""Your preferences for the app, saved in app/data/settings.json. Change them in the Settings tab."""
import json
from pathlib import Path

PATH = Path(__file__).resolve().parent / "data" / "settings.json"

DEFAULTS = {
    "refresh_minutes": 10,          # how often the chart and prices reload
    "timeframe": "1D",              # default chart timeframe: 1W, 1D, 4h, 1h, 5m, 1m
    "chart": "Signals chart",       # or "TradingView Advanced"
    "stop_atr": 2.0,                # stop loss distance, in ATR(14)
    "target_atr": 3.0,              # target distance, in ATR(14)
    "signals_window_days": 30,      # default window of the Signals tab
    "deriv_app_id": "1089",         # Deriv's public app id; use your own if you register one
    "auto_update": True,            # desktop app: install a newer release as soon as it is found
    "sound_enabled": True,          # play the signal sound on a new BUY or SELL signal
    "sound_seconds": 10,            # how long the signal sound plays, in seconds
}


def load() -> dict:
    try:
        saved = json.loads(PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        saved = {}
    return {**DEFAULTS, **{k: v for k, v in saved.items() if k in DEFAULTS}}


def save(values: dict):
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps({**load(), **values}, indent=1), encoding="utf-8")
