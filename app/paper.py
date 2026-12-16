"""A simulated paper-trading account. No broker, no keys, no real orders: everything lives in one JSON file.

The account follows a strategy's target weights (share of capital per ticker). Every rebalance goes through
the risk limits first:

- no leverage: the sum of absolute weights is scaled down to at most `max_gross` (default 1.0)
- no single position above `max_weight` of equity (default 20%)
- shorts only if `allow_short` is on
- a daily loss stop: once equity has fallen more than `max_daily_loss` (default 2%) since the last
  close-of-day mark, rebalances are refused for the rest of the day; only "flatten" still works
- trading cost of `cost_bps` per side on every order's notional
"""
import datetime as dt
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "app" / "data" / "paper" / "portfolio.json"


@dataclass
class Limits:
    max_gross: float = 1.0
    max_weight: float = 0.20
    allow_short: bool = False
    max_daily_loss: float = 0.02
    cost_bps: float = 5.0


class RiskLimitError(RuntimeError):
    pass


def _now():
    return dt.datetime.now().isoformat(timespec="seconds")


def apply_limits(targets: dict, limits: Limits) -> dict:
    """Clean target weights: drop NaN, no shorts unless allowed, cap each one, then cap the total."""
    w = {}
    for t, x in targets.items():
        try:
            x = float(x)
        except (TypeError, ValueError):
            continue
        if math.isnan(x) or x == 0:
            continue
        if x < 0 and not limits.allow_short:
            continue
        w[t] = max(-limits.max_weight, min(limits.max_weight, x))
    gross = sum(abs(x) for x in w.values())
    if gross > limits.max_gross > 0:
        k = limits.max_gross / gross
        w = {t: x * k for t, x in w.items()}
    return w


class PaperAccount:
    def __init__(self, path=DEFAULT_PATH):
        self.path = Path(path)
        if self.path.exists():
            self.state = json.loads(self.path.read_text(encoding="utf-8"))
        else:
            self.state = None

    # ---------------------------------------------------------------- setup and storage

    @property
    def exists(self):
        return self.state is not None

    def open(self, capital: float, limits: Limits = None):
        if capital <= 0:
            raise ValueError("starting capital must be positive")
        self.state = {
            "created": _now(), "start_capital": float(capital), "cash": float(capital),
            "positions": {}, "last_prices": {}, "trades": [], "marks": [],
            "limits": asdict(limits or Limits()), "strategy": None,
        }
        self.mark({}, note="opened")
        self.save()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        tmp.replace(self.path)

    def reset(self):
        if self.path.exists():
            self.path.unlink()
        self.state = None

    @property
    def limits(self) -> Limits:
        return Limits(**self.state["limits"])

    def set_limits(self, limits: Limits):
        self.state["limits"] = asdict(limits)
        self.save()

    # ---------------------------------------------------------------- valuation

    def _price(self, t, prices):
        p = prices.get(t, self.state["last_prices"].get(t))
        if p is None or not (p > 0):
            raise KeyError(f"no price for {t}")
        return float(p)

    def equity(self, prices: dict = None) -> float:
        prices = prices or {}
        return self.state["cash"] + sum(sh * self._price(t, prices) for t, sh in self.state["positions"].items())

    def holdings(self, prices: dict = None):
        prices = prices or {}
        eq = self.equity(prices)
        rows = []
        for t, sh in sorted(self.state["positions"].items()):
            p = self._price(t, prices)
            rows.append({"ticker": t, "shares": sh, "price": p, "value": sh * p, "weight": sh * p / eq if eq else 0.0})
        return rows

    def mark(self, prices: dict, note="mark"):
        """Record equity at current prices (call it once a day, or after a rebalance)."""
        self.state["last_prices"].update({t: float(p) for t, p in prices.items() if p and p > 0})
        self.state["marks"].append({"time": _now(), "equity": self.equity(prices), "note": note})
        self.save()

    def day_start_equity(self, today=None):
        """Equity at the last mark made before today (the reference for the daily loss stop)."""
        today = (today or dt.date.today()).isoformat()
        before = [m for m in self.state["marks"] if m["time"][:10] < today]
        return before[-1]["equity"] if before else self.state["marks"][0]["equity"]

    def daily_loss(self, prices: dict, today=None) -> float:
        ref = self.day_start_equity(today)
        return 1 - self.equity(prices) / ref if ref else 0.0

    # ---------------------------------------------------------------- trading

    def plan(self, targets: dict, prices: dict):
        """Orders that would move the account to `targets` (after limits). Returns (weights used, orders)."""
        lim = self.limits
        w = apply_limits(targets, lim)
        w = {t: x for t, x in w.items() if t in prices and prices[t] and prices[t] > 0}
        eq = self.equity(prices)
        want = {t: int(x * eq / prices[t]) for t, x in w.items()}   # whole shares, rounded toward zero
        orders = []
        for t in sorted(set(want) | set(self.state["positions"])):
            have = self.state["positions"].get(t, 0)
            delta = want.get(t, 0) - have
            if delta:
                p = self._price(t, prices)
                orders.append({"ticker": t, "side": "BUY" if delta > 0 else "SELL", "shares": abs(delta),
                               "price": p, "notional": abs(delta) * p, "cost": abs(delta) * p * lim.cost_bps / 1e4})
        return w, orders

    def rebalance(self, targets: dict, prices: dict, strategy=None, today=None):
        lim = self.limits
        loss = self.daily_loss(prices, today)
        if loss > lim.max_daily_loss:
            raise RiskLimitError(f"daily loss stop: down {loss:.2%} today, limit {lim.max_daily_loss:.2%}. "
                                 "Rebalances are blocked until tomorrow; flatten still works.")
        w, orders = self.plan(targets, prices)
        self._execute(orders, strategy or "manual")
        self.state["strategy"] = strategy
        self.mark(prices, note=f"rebalance {strategy or ''}".strip())
        return w, orders

    def flatten(self, prices: dict):
        """Close every position (the kill switch). Never blocked by the loss stop."""
        orders = self.plan({}, prices)[1]
        self._execute(orders, "flatten")
        self.mark(prices, note="flatten")
        return orders

    def _execute(self, orders, reason):
        pos = self.state["positions"]
        for o in orders:
            sign = 1 if o["side"] == "BUY" else -1
            self.state["cash"] -= sign * o["notional"] + o["cost"]
            n = pos.get(o["ticker"], 0) + sign * o["shares"]
            if n:
                pos[o["ticker"]] = n
            else:
                pos.pop(o["ticker"], None)
            self.state["last_prices"][o["ticker"]] = o["price"]
            self.state["trades"].append({**o, "time": _now(), "reason": reason})
