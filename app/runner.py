"""Compute today's target positions of one strategy of this repo, for the paper portfolio.

    python app/runner.py aqr-tsmom

The strategy script runs unchanged (it still walks its price history internally to build today's weights).
Before it starts, the runner wraps `save_positions` of strategies/_lib/bt.py, which receives today's target
positions, and writes to app/data/runs/<slug>/:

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
    from _lib import bt

    strat = BY_SLUG[slug]
    out = Path(out_dir) if out_dir else RUNS / slug
    out.mkdir(parents=True, exist_ok=True)
    captured = {"positions": None}
    orig_save = bt.save_positions

    def save_positions(s, df):
        captured["positions"] = df.copy()
        return orig_save(s, df)

    bt.save_positions = save_positions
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
        bt.save_positions = orig_save

    if captured["positions"] is not None:
        captured["positions"].to_csv(out / "positions.csv", index_label="name")
    elif (out / "positions.csv").exists():
        (out / "positions.csv").unlink()
    meta["finished"] = dt.datetime.now().isoformat(timespec="seconds")
    (out / "output.txt").write_text(buf.getvalue(), encoding="utf-8")
    (out / "meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    return meta


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("slug", choices=sorted(BY_SLUG))
    a = p.parse_args()
    meta = run(a.slug)
    print(f"\n[runner] {a.slug}: {meta['status']}")
    return 0 if meta["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
