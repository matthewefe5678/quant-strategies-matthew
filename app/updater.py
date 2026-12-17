"""Updates for the Windows desktop app, from the GitHub releases of this repository.

A release is a tag `vX.Y.Z` with two assets, built by .github/workflows/windows-release.yml:
`CrystalDesk-Setup-X.Y.Z.exe` and `CrystalDesk-Setup-X.Y.Z.exe.sha256`.

The app checks for a newer release when it starts and every few hours. When it finds one, it shows a banner
and a desktop notification; with "Install updates automatically" on (Settings), it installs it right away.
Installing downloads the setup file, checks its SHA-256 against the published one, runs it silently and lets
the installer close and restart the app. Nothing is installed if the checksum does not match.
"""
import hashlib
import json
import os
import platform
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import requests

APP = Path(__file__).resolve().parent
sys.path.insert(0, str(APP))

from version import __version__  # noqa: E402

REPO = os.environ.get("CRYSTAL_DESK_REPO", "matthewefe5678/quant-strategies-matthew")
API = f"https://api.github.com/repos/{REPO}/releases/latest"
CACHE = APP / "data" / "update_check.json"
CHECK_EVERY = 3 * 3600


def _ver(s):
    m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", s or "")
    return tuple(int(x) for x in m.groups()) if m else (0, 0, 0)


def is_desktop_install():
    """True when running from the Windows installer's bundled Python."""
    return platform.system() == "Windows" and (APP.parent / "python" / "pythonw.exe").exists()


def latest(force=False):
    """{'version', 'tag', 'setup_url', 'sha_url', 'notes', 'newer'} for the latest release, or None if unreachable."""
    try:
        cached = json.loads(CACHE.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        cached = None
    if cached and not force and time.time() - cached.get("checked", 0) < CHECK_EVERY:
        info = cached["info"]
    else:
        try:
            r = requests.get(API, timeout=15, headers={"Accept": "application/vnd.github+json",
                                                       "User-Agent": "crystal-desk-updater"})
            if r.status_code == 404:
                info = None
            else:
                r.raise_for_status()
                j = r.json()
                assets = {a["name"]: a["browser_download_url"] for a in j.get("assets", [])}
                setup = next((n for n in assets if n.lower().endswith(".exe")), None)
                info = {"tag": j.get("tag_name"), "version": ".".join(map(str, _ver(j.get("tag_name")))),
                        "setup_url": assets.get(setup), "sha_url": assets.get(f"{setup}.sha256") if setup else None,
                        "notes": (j.get("body") or "")[:2000], "name": setup}
        except Exception:
            return None
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps({"checked": time.time(), "info": info}), encoding="utf-8")
    if not info:
        return None
    info = dict(info)
    info["newer"] = _ver(info["tag"]) > _ver(__version__) and bool(info.get("setup_url"))
    return info


def install(info):
    """Download, verify and start the silent installer. Returns a message; raises on failure."""
    if not is_desktop_install():
        raise RuntimeError("updates install only in the Windows desktop app; run `git pull` for a source checkout")
    if not info.get("sha_url"):
        raise RuntimeError("the release has no .sha256 file, so the download cannot be verified")
    tmp = Path(tempfile.gettempdir()) / info["name"]
    with requests.get(info["setup_url"], stream=True, timeout=60) as r:
        r.raise_for_status()
        h = hashlib.sha256()
        with tmp.open("wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
                h.update(chunk)
    want = requests.get(info["sha_url"], timeout=30).text.split()[0].strip().lower()
    if h.hexdigest().lower() != want:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("checksum mismatch: the download was discarded")
    flags = 0x00000008 | 0x00000200      # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(tmp), "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/CLOSEAPPLICATIONS"],
                     creationflags=flags, close_fds=True)
    return f"Installing version {info['version']}. The app closes and reopens by itself."
