import datetime as dt

import pytest

from paper import Limits, PaperAccount, RiskLimitError, apply_limits


def test_limits_cap_each_and_total_and_drop_shorts():
    w = apply_limits({"A": 0.5, "B": 0.3, "C": -0.2, "D": float("nan")}, Limits(max_weight=0.4, max_gross=0.5))
    assert "C" not in w and "D" not in w
    assert w["A"] == pytest.approx(0.4 * 0.5 / 0.7)
    assert sum(abs(x) for x in w.values()) == pytest.approx(0.5)


def test_shorts_allowed_when_on():
    w = apply_limits({"A": 0.3, "B": -0.3}, Limits(allow_short=True, max_weight=0.5))
    assert w == {"A": 0.3, "B": -0.3}


def test_rebalance_flatten_and_costs(tmp_path):
    a = PaperAccount(tmp_path / "p.json")
    a.open(10_000, Limits(max_weight=0.5, cost_bps=10))
    w, orders = a.rebalance({"SPY": 0.5, "TLT": 0.5}, {"SPY": 100.0, "TLT": 50.0}, strategy="x")
    assert a.state["positions"] == {"SPY": 50, "TLT": 100}
    fees = sum(o["cost"] for o in orders)
    assert fees == pytest.approx(10_000 * 10 / 1e4)
    assert a.equity({"SPY": 100.0, "TLT": 50.0}) == pytest.approx(10_000 - fees)
    # persisted
    b = PaperAccount(tmp_path / "p.json")
    assert b.state["positions"] == {"SPY": 50, "TLT": 100}
    b.flatten({"SPY": 110.0, "TLT": 50.0})
    assert b.state["positions"] == {}
    assert b.state["cash"] > 10_000 - 3 * fees


def test_no_leverage_never_spends_more_than_equity(tmp_path):
    a = PaperAccount(tmp_path / "p.json")
    a.open(10_000, Limits(max_weight=1.0, cost_bps=0))
    a.rebalance({"A": 3.0, "B": 2.0}, {"A": 10.0, "B": 10.0})
    assert a.state["cash"] >= 0


def test_daily_loss_stop_blocks_rebalance_but_not_flatten(tmp_path):
    a = PaperAccount(tmp_path / "p.json")
    a.open(10_000, Limits(max_weight=1.0, cost_bps=0, max_daily_loss=0.02))
    a.rebalance({"A": 1.0}, {"A": 100.0})
    for m in a.state["marks"]:       # pretend everything so far happened yesterday
        m["time"] = (dt.date.today() - dt.timedelta(days=1)).isoformat() + "T16:00:00"
    with pytest.raises(RiskLimitError):
        a.rebalance({"A": 0.5}, {"A": 95.0})
    a.flatten({"A": 95.0})
    assert a.state["positions"] == {}


def test_missing_price_is_skipped_in_plan(tmp_path):
    a = PaperAccount(tmp_path / "p.json")
    a.open(10_000)
    w, orders = a.plan({"A": 0.1, "B": 0.1}, {"A": 10.0})
    assert [o["ticker"] for o in orders] == ["A"]


def test_fractional_quantities_for_crypto(tmp_path):
    a = PaperAccount(tmp_path / "p.json", fractional=lambda t: t.endswith("USDT"))
    a.open(10_000, Limits(max_weight=0.5, cost_bps=0))
    a.rebalance({"BTCUSDT": 0.2, "SPY": 0.2}, {"BTCUSDT": 90_000.0, "SPY": 600.0})
    assert a.state["positions"]["BTCUSDT"] == pytest.approx(2000 / 90_000, abs=1e-6)
    assert a.state["positions"]["SPY"] == 3


def test_manual_order_respects_limits(tmp_path):
    a = PaperAccount(tmp_path / "p.json", fractional=lambda t: True)
    a.open(10_000, Limits(max_weight=0.2, cost_bps=0))
    prices = {"ETHUSDT": 3000.0, "EURUSD": 1.1}
    a.order("ETHUSDT", 1500, prices)
    assert a.state["positions"]["ETHUSDT"] == pytest.approx(0.5)
    with pytest.raises(RiskLimitError):
        a.order("ETHUSDT", 1000, prices)          # would be 25% of equity
    with pytest.raises(RiskLimitError):
        a.order("EURUSD", -500, prices)           # shorts off
    a.order("ETHUSDT", -1500, prices)
    assert "ETHUSDT" not in a.state["positions"]
