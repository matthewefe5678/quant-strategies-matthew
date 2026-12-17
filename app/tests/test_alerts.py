import pytest

import alerts


@pytest.fixture(autouse=True)
def tmp_dirs(monkeypatch, tmp_path):
    for name, val in {"DIR": tmp_path, "CONFIG": tmp_path / "config.json", "STATE": tmp_path / "s.json",
                      "LOG": tmp_path / "a.jsonl", "PIDFILE": tmp_path / "w.pid"}.items():
        monkeypatch.setattr(alerts, name, val)
    monkeypatch.setattr(alerts, "desktop_notify", lambda *a: None)
    monkeypatch.setattr(alerts, "play_signal_sound", lambda *a: None)


def test_diff_names_every_change():
    old = {"A": 1, "B": -1, "C": 0, "D": 1}
    new = {"A": 1, "B": 1, "C": -1, "E": 1}
    got = {t: ev for t, ev, _, _ in alerts.diff(old, new)}
    assert got == {"B": "FLIP LONG", "C": "NEW SHORT", "D": "EXIT", "E": "NEW LONG"}


def test_first_check_records_then_alerts_on_change(monkeypatch):
    signals = iter([
        {"BTCUSDT": (1, 0.1, 40000.0), "ETHUSDT": (0, 0.0, 1300.0)},
        {"BTCUSDT": (-1, -0.1, 39000.0), "ETHUSDT": (1, 0.05, 1350.0)},
    ])
    monkeypatch.setattr(alerts, "compute", lambda kind, key: next(signals))
    w = [["markets", "Large caps"]]
    assert alerts.check(w) == []
    ev = alerts.check(w)
    assert {(e["ticker"], e["event"]) for e in ev} == {("BTCUSDT", "FLIP SHORT"), ("ETHUSDT", "NEW LONG")}
    assert len(alerts.read_alerts()) == 2
    assert alerts.status()["last_count"] == 2


def test_failed_signal_is_logged_as_error(monkeypatch):
    def boom(kind, key):
        raise RuntimeError("feed down")
    monkeypatch.setattr(alerts, "compute", boom)
    ev = alerts.check([["markets", "Meme"]])
    assert ev[0]["event"] == "ERROR" and "feed down" in ev[0]["detail"]


def test_sound_plays_only_on_buy_or_sell(monkeypatch):
    played = []
    monkeypatch.setattr(alerts, "play_signal_sound", lambda *a: played.append(1))
    signals = iter([{"BTCUSDT": (1, 0.1, 40000.0)}, {"BTCUSDT": (0, 0.0, 39000.0)},
                    {"BTCUSDT": (-1, -0.1, 38000.0)}])
    monkeypatch.setattr(alerts, "compute", lambda kind, key: next(signals))
    monkeypatch.setattr(alerts, "_levels", lambda *a: {})
    w = [["markets", "Large caps"]]
    alerts.check(w)                      # first look: nothing
    alerts.check(w)                      # EXIT: no sound
    assert played == []
    alerts.check(w)                      # NEW SHORT: sound
    assert played == [1]


def test_sound_command_uses_the_set_duration(tmp_path):
    f = tmp_path / "a.mp3"
    assert alerts.sound_command(7, f, "Darwin") == ["afplay", "-t", "7", str(f)]
    win = alerts.sound_command(7, f, "Windows")
    assert win[0] == "powershell" and "MediaPlayer" in win[-1] and "CD_SECONDS" in win[-1]


def test_sound_file_ships_with_the_app():
    assert alerts.SOUND.exists() and alerts.SOUND.read_bytes()[:3] == b"ID3"
