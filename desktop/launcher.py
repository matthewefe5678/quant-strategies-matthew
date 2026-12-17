"""Crystal Desk desktop launcher (Windows): starts the app's local server and opens it in its own window.

The installer's shortcut runs this with the bundled Python:  python\\pythonw.exe desktop\\launcher.py
It also works from a source checkout:                       python desktop/launcher.py

- the Streamlit server listens on 127.0.0.1 only, on a free port
- the window is a native one (Edge WebView2, through pywebview); without it, the default browser opens
- closing the window stops the server
"""
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "app"
LOG = APP / "data" / "desktop.log"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_healthy(port, proc, timeout=120):
    url = f"http://127.0.0.1:{port}/_stcore/health"
    t0 = time.time()
    while time.time() - t0 < timeout:
        if proc.poll() is not None:
            return False
        try:
            if urllib.request.urlopen(url, timeout=2).read().strip() == b"ok":
                return True
        except Exception:
            time.sleep(0.4)
    return False


def main():
    LOG.parent.mkdir(parents=True, exist_ok=True)
    port = free_port()
    py = Path(sys.executable)
    if py.name.lower() == "pythonw.exe":                 # the server itself runs without a console window
        py = py.with_name("python.exe") if py.with_name("python.exe").exists() else py
    env = dict(os.environ, PYTHONIOENCODING="utf-8", STREAMLIT_BROWSER_GATHER_USAGE_STATS="false")
    flags = 0x08000000 if os.name == "nt" else 0       # CREATE_NO_WINDOW
    log = LOG.open("a", encoding="utf-8")
    server = subprocess.Popen(
        [str(py), "-m", "streamlit", "run", str(APP / "dashboard.py"), "--server.headless", "true",
         "--server.address", "127.0.0.1", "--server.port", str(port), "--global.developmentMode", "false"],
        cwd=str(ROOT), env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=flags)
    try:
        if not wait_healthy(port, server):
            raise SystemExit(f"the app did not start; see {LOG}")
        url = f"http://127.0.0.1:{port}/"
        try:
            import webview
            webview.create_window("Crystal Desk", url, width=1560, height=980, min_size=(1100, 720),
                                  background_color="#070b1a")
            webview.start()
        except Exception as e:
            print(f"native window unavailable ({e}); opening the browser", file=log, flush=True)
            import webbrowser
            webbrowser.open(url)
            server.wait()                                # keep running until the server stops
    finally:
        if server.poll() is None:
            server.terminate()
            try:
                server.wait(10)
            except subprocess.TimeoutExpired:
                server.kill()


if __name__ == "__main__":
    main()
