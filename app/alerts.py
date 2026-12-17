"""Signal alerts: tell me when a watched signal changes.

A watched signal is one of the Portfolio tab's signals (a repo strategy, or the trend signal on a pair category).
Every check recomputes it and compares each instrument's direction with the last check:

    NEW LONG     flat  -> long          NEW SHORT    flat  -> short
    FLIP LONG    short -> long          FLIP SHORT   long  -> short
    EXIT         long or short -> flat

Each change is appended to app/data/alerts/alerts.jsonl. The dashboard shows them in the Alerts tab, as a
toast and as a browser notification; the watcher also sends a desktop notification (macOS, Windows, Linux),
with no account or key. The first check of a signal only records its state, so you are not flooded.

    python app/alerts.py check          # one check of every watched signal
    python app/alerts.py watch          # check every N minutes (set in the Alerts tab) until stopped
"""
import argparse
import datetime as dt
import json
import os
import platform
import shutil
import subprocess
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parent
ROOT = APP.parent
sys.path.insert(0, str(APP))

DIR = APP / "data" / "alerts"
CONFIG = DIR / "config.json"
STATE = DIR / "last_signals.json"
LOG = DIR / "alerts.jsonl"
PIDFILE = DIR / "watcher.pid"
RUNS = APP / "data" / "runs"

DEFAULT_CONFIG = {"watched": [["markets", "Large caps"]], "interval_minutes": 60, "desktop": True}
EVENTS = {(0, 1): "NEW LONG", (0, -1): "NEW SHORT", (-1, 1): "FLIP LONG", (1, -1): "FLIP SHORT",
          (1, 0): "EXIT", (-1, 0): "EXIT"}


# ---------------------------------------------------------------- storage

def _read(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def _write(p, obj):
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, indent=1), encoding="utf-8")
    tmp.replace(p)


def load_config():
    return {**DEFAULT_CONFIG, **_read(CONFIG, {})}


def save_config(cfg):
    _write(CONFIG, cfg)


def read_alerts(limit=500):
    if not LOG.exists():
        return []
    lines = LOG.read_text(encoding="utf-8").splitlines()[-limit:]
    return [json.loads(x) for x in lines if x.strip()]


def _append(events):
    DIR.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        for e in events:
            f.write(json.dumps(e) + "\n")


# ---------------------------------------------------------------- signals

def slug_of(kind, key):
    import market_signal
    return key if kind == "strategy" else market_signal.slug_for(key)


def label_of(kind, key):
    from catalog import BY_SLUG
    return BY_SLUG[key].name if kind == "strategy" else f"Trend · {key}"


def compute(kind, key):
    """Recompute one signal; returns {ticker: (direction, weight, last price or None)} or raises."""
    import pandas as pd

    if kind == "strategy":
        p = subprocess.run([sys.executable, str(APP / "runner.py"), key], cwd=str(ROOT), capture_output=True,
                           text=True, timeout=900, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        if p.returncode != 0:
            raise RuntimeError((p.stdout.strip().splitlines() or [p.stderr[-300:]])[-1])
    else:
        import market_signal
        m = market_signal.run(key)
        if m["status"] != "ok":
            raise RuntimeError(m["status"])
    f = RUNS / slug_of(kind, key) / "positions.csv"
    pos = pd.read_csv(f, index_col=0)
    if "weight" not in pos.columns:
        raise RuntimeError("this signal has no weights")
    out = {}
    for t, r in pos.iterrows():
        w = float(r["weight"]) if r["weight"] == r["weight"] else 0.0
        d = 0 if abs(w) < 1e-9 else (1 if w > 0 else -1)
        px = float(r["last_close"]) if "last_close" in pos.columns and r["last_close"] == r["last_close"] else None
        out[str(t)] = (d, w, px)
    return out


def _levels(ticker, side, px):
    """Entry, stop loss and target for a new signal (pairs only: they have the daily candles for the ATR)."""
    try:
        import market_signal
        import markets
        if markets.is_market(ticker):
            entry, stop, target = market_signal.levels_now(ticker, side)
            return {"entry": entry, "stop": stop, "target": target}
    except Exception:
        pass
    return {"entry": px, "stop": None, "target": None}


def diff(old: dict, new: dict):
    """Changes between two {ticker: direction} maps: [(ticker, event, old, new)]."""
    out = []
    for t in sorted(set(old) | set(new)):
        a, b = int(old.get(t, 0)), int(new.get(t, 0))
        if a != b:
            out.append((t, EVENTS[(a, b)], a, b))
    return out


def check(watched=None, notify=True):
    """Check every watched signal once. Returns the list of new alert events."""
    cfg = load_config()
    watched = watched if watched is not None else cfg["watched"]
    state = _read(STATE, {})
    now = dt.datetime.now().isoformat(timespec="seconds")
    events = []
    for kind, key in watched:
        slug = slug_of(kind, key)
        try:
            sig = compute(kind, key)
        except Exception as e:
            events.append({"time": now, "slug": slug, "signal": label_of(kind, key), "ticker": "",
                           "event": "ERROR", "detail": str(e)[:200]})
            continue
        new = {t: d for t, (d, _, _) in sig.items()}
        first = slug not in state
        if not first:
            for t, ev, a, b in diff(state[slug], new):
                w, px = sig.get(t, (0, 0.0, None))[1:]
                e = {"time": now, "slug": slug, "signal": label_of(kind, key), "ticker": t,
                     "event": ev, "old": a, "new": b, "weight": round(w, 4), "price": px}
                if b != 0:
                    e["side"] = "BUY" if b > 0 else "SELL"
                    e.update(_levels(t, e["side"], px))
                events.append(e)
        state[slug] = new
    _write(STATE, state)
    real = [e for e in events if e["event"] != "ERROR"]
    _append(events)
    meta = _read(DIR / "status.json", {})
    meta.update({"last_check": now, "last_count": len(real)})
    _write(DIR / "status.json", meta)
    if notify and any(e.get("side") in ("BUY", "SELL") and e["event"] != "EXIT" for e in real):
        play_signal_sound()
    if notify and cfg.get("desktop", True) and real:
        desktop_notify(f"{len(real)} new signal{'s' if len(real) > 1 else ''}",
                       "; ".join(f"{e['event']} {e['ticker']}" for e in real[:6]) + (" …" if len(real) > 6 else ""))
    return events


def status():
    return _read(DIR / "status.json", {})


# ---------------------------------------------------------------- desktop notifications (no extra packages)

def desktop_notify(title, body):
    """Best effort: macOS Notification Center, Windows balloon, Linux notify-send. Never raises."""
    title = f"Crystal Desk · {title}"
    try:
        system = platform.system()
        if system == "Darwin":
            script = f"display notification {json.dumps(body)} with title {json.dumps(title)}"
            subprocess.run(["osascript", "-e", script], timeout=10, capture_output=True)
        elif system == "Windows":
            ps = ("Add-Type -AssemblyName System.Windows.Forms;"
                  "$n=New-Object System.Windows.Forms.NotifyIcon;$n.Icon=[System.Drawing.SystemIcons]::Information;"
                  "$n.Visible=$true;$n.ShowBalloonTip(10000,$env:CD_TITLE,$env:CD_BODY,'Info');Start-Sleep 6;$n.Dispose()")
            subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps],
                             env=dict(os.environ, CD_TITLE=title, CD_BODY=body))
        elif shutil.which("notify-send"):
            subprocess.run(["notify-send", "--app-name=Crystal Desk", title, body], timeout=10, capture_output=True)
    except Exception:
        pass


# ---------------------------------------------------------------- signal sound (no extra packages)

SOUND = APP / "static" / "sounds" / "alert.mp3"


def _sound_settings():
    try:
        import settings
    except ImportError:
        sys.path.insert(0, str(APP))
        import settings
    cfg = settings.load()
    return bool(cfg.get("sound_enabled", True)), max(1, min(45, int(cfg.get("sound_seconds", 10))))


def sound_command(seconds, path=SOUND, system=None):
    """The command that plays `path` for `seconds` on this computer, or None if it has no player."""
    system = system or platform.system()
    if system == "Windows":
        ps = ("Add-Type -AssemblyName PresentationCore;"
              "$p=New-Object System.Windows.Media.MediaPlayer;$p.Open([uri]$env:CD_SOUND);$p.Volume=1;"
              "Start-Sleep -Milliseconds 400;$p.Play();Start-Sleep -Seconds $env:CD_SECONDS;$p.Stop();$p.Close()")
        return ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps]
    if system == "Darwin":
        return ["afplay", "-t", str(seconds), str(path)]
    if shutil.which("ffplay"):
        return ["ffplay", "-nodisp", "-autoexit", "-loglevel", "quiet", "-t", str(seconds), str(path)]
    if shutil.which("mpg123"):
        return ["timeout", str(seconds), "mpg123", "-q", str(path)]
    return None


def play_signal_sound(seconds=None):
    """Play the signal sound for the time set in Settings, in the background. Never raises."""
    try:
        enabled, default = _sound_settings()
        if seconds is None:
            if not enabled:
                return False
            seconds = default
        cmd = sound_command(seconds)
        if not cmd or not SOUND.exists():
            return False
        kw = {"creationflags": 0x08000000} if platform.system() == "Windows" else {"start_new_session": True}
        subprocess.Popen(cmd, env=dict(os.environ, CD_SOUND=SOUND.as_uri(), CD_SECONDS=str(seconds)),
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- background watcher

def watcher_pid():
    try:
        pid = int(PIDFILE.read_text())
    except (FileNotFoundError, ValueError):
        return None
    try:
        os.kill(pid, 0)
        return pid
    except (OSError, SystemError):
        return None


def start_watcher():
    if watcher_pid():
        return watcher_pid()
    DIR.mkdir(parents=True, exist_ok=True)
    kw = {"creationflags": 0x00000008 | 0x00000200} if platform.system() == "Windows" else {"start_new_session": True}
    log = open(DIR / "watcher.log", "a", encoding="utf-8")
    p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "watch"], cwd=str(ROOT),
                         stdout=log, stderr=subprocess.STDOUT, **kw)
    PIDFILE.write_text(str(p.pid))
    return p.pid


def stop_watcher():
    pid = watcher_pid()
    if pid:
        import signal
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    PIDFILE.unlink(missing_ok=True)


def watch():
    PIDFILE.parent.mkdir(parents=True, exist_ok=True)
    PIDFILE.write_text(str(os.getpid()))
    print(f"{dt.datetime.now():%H:%M:%S} watcher started", flush=True)
    while True:
        cfg = load_config()
        try:
            ev = check(cfg["watched"])
            print(f"{dt.datetime.now():%H:%M:%S} checked {len(cfg['watched'])} signals, {len(ev)} events", flush=True)
        except Exception as e:
            print(f"{dt.datetime.now():%H:%M:%S} check failed: {e}", flush=True)
        time.sleep(max(1, int(cfg["interval_minutes"])) * 60)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["check", "watch"])
    a = p.parse_args()
    if a.command == "watch":
        watch()
    else:
        for e in check():
            print(e)


if __name__ == "__main__":
    main()
