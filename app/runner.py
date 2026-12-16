"""Run one strategy of this repo and save what it computed, for the dashboard.

    python app/runner.py aqr-tsmom [--start 2010-01-01] [--cost-bps 5]

The strategy runs unchanged. Before it starts, the runner wraps two functions of strategies/_lib/bt.py:
`show` (which receives every daily return series the strategy prints) and `save_positions` (which receives
today's target positions). Their arguments are written to app/data/runs/<slug>/:

    returns.csv     one column per return series (the first one is the strategy itself)
    positions.csv   today's target positions as the strategy wrote them
    meta.json       slug, arguments, start and end time, exit status
    output.txt      everything the strategy printed

The dashboard starts this in a separate process, so a failing strategy cannot break the app.
"""
import argparse
import contextlib
import datetime as dt
import io
import json
import runpy
import sys
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
sys.path.insert(0, str(ROOT / "strategies"))

from catalog import BY_SLUG  # noqa: E402

RUNS = ROOT / "app" / "data" / "runs"


class _Tee(io.TextIOBase):
    def __init__(self, *streams):
        self.streams = streams

    def write(self, s):
        for st in self.streams:
            st.write(s)
        return len(s)

    def flush(self):
        for st in self.streams:
            st.flush()


def run(slug, extra_args=(), out_dir=None):
    """Run a strategy in this process and save its results. Returns the meta dict."""
    import pandas as pd
    from _lib import bt

    strat = BY_SLUG[slug]
    out = Path(out_dir) if out_dir else RUNS / slug
    out.mkdir(parents=True, exist_ok=True)
    captured = {"series": {}, "positions": None}

    orig_show, orig_save = bt.show, bt.save_positions

    def show(results, notes=None):
        for name, val in results.items():
            if name not in captured["series"]:
                captured["series"][name] = pd.Series(val[0]).astype(float)
        return orig_show(results, notes)

    def save_positions(s, df):
        captured["positions"] = df.copy()
        return orig_save(s, df)

    bt.show, bt.save_positions = show, save_positions
    meta = {"slug": slug, "args": list(extra_args), "started": dt.datetime.now().isoformat(timespec="seconds")}
    buf = io.StringIO()
    old_argv = sys.argv
    sys.argv = [str(strat.script), *extra_args]
    try:
        with contextlib.redirect_stdout(_Tee(sys.stdout, buf)):
            runpy.run_path(str(strat.script), run_name="__main__")
        meta["status"] = "ok"
    except SystemExit as e:
        meta["status"] = "ok" if not e.code else f"exit {e.code}"
    except Exception as e:  # report the error, keep what was captured
        meta["status"] = f"error: {e.__class__.__name__}: {e}"
        buf.write("\n" + traceback.format_exc())
    finally:
        sys.argv = old_argv
        bt.show, bt.save_positions = orig_show, orig_save

    if captured["series"]:
        pd.DataFrame(captured["series"]).sort_index().to_csv(out / "returns.csv", index_label="date")
    elif (out / "returns.csv").exists():
        (out / "returns.csv").unlink()
    if captured["positions"] is not None:
        captured["positions"].to_csv(out / "positions.csv", index_label="name")
    elif (out / "positions.csv").exists():
        (out / "positions.csv").unlink()
    meta["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    meta["series"] = list(captured["series"])
    (out / "output.txt").write_text(buf.getvalue(), encoding="utf-8")
    (out / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("slug", choices=sorted(BY_SLUG))
    p.add_argument("--start", help="backtest start date, YYYY-MM-DD")
    p.add_argument("--cost-bps", type=float, help="trading cost in basis points")
    a = p.parse_args()
    extra = []
    if a.start:
        extra += ["--start", a.start]
    if a.cost_bps is not None:
        extra += ["--cost-bps", f"{a.cost_bps:g}"]
    meta = run(a.slug, extra)
    print(f"\n[runner] {a.slug}: {meta['status']}")
    return 0 if meta["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
