import pytest

import updater


class FakeResp:
    status_code = 200

    def __init__(self, j):
        self._j = j

    def raise_for_status(self):
        pass

    def json(self):
        return self._j


def test_version_compare():
    assert updater._ver("v1.10.0") > updater._ver("1.9.9")
    assert updater._ver("garbage") == (0, 0, 0)


def test_latest_detects_newer_release(monkeypatch, tmp_path):
    monkeypatch.setattr(updater, "CACHE", tmp_path / "c.json")
    monkeypatch.setattr(updater, "__version__", "1.0.0")
    rel = {"tag_name": "v1.2.0", "body": "notes", "assets": [
        {"name": "CrystalDesk-Setup-1.2.0.exe", "browser_download_url": "https://x/setup.exe"},
        {"name": "CrystalDesk-Setup-1.2.0.exe.sha256", "browser_download_url": "https://x/setup.exe.sha256"}]}
    monkeypatch.setattr(updater.requests, "get", lambda *a, **k: FakeResp(rel))
    info = updater.latest(force=True)
    assert info["newer"] and info["version"] == "1.2.0" and info["sha_url"].endswith(".sha256")
    monkeypatch.setattr(updater, "__version__", "1.2.0")
    assert updater.latest()["newer"] is False          # served from the cache, same version


def test_install_refuses_outside_desktop_app(monkeypatch):
    monkeypatch.setattr(updater, "is_desktop_install", lambda: False)
    with pytest.raises(RuntimeError):
        updater.install({"setup_url": "x", "sha_url": "y", "name": "s.exe", "version": "9"})
