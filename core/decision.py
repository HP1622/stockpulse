"""Turn a signal into a plain decision: Buy / Sell / Wait, with entry, stop, targets and size."""
from __future__ import annotations

import math

import config


def verdict(r: dict, edge: float | None = None) -> dict:
    """r = output of signals.analyze. edge = backtest hit rate minus naive rate (optional)."""
    s, conf = r["score"], r["confidence"]
    lv = r["levels"]
    atr, close = lv["atr"], r["close"]

    weak_history = edge is not None and edge < -0.03
    # News that agrees with the chart lowers the bar a little
    news_backed = r.get("news_count", 0) > 0 and r.get("news_score", 0) * s > 0
    bar = config.SIGNAL_THRESHOLD if news_backed else config.ACTION_THRESHOLD
    if s >= bar and conf != "Low" and not weak_history:
        action = "BUY"
    elif s <= -bar and conf != "Low" and not weak_history:
        action = "SELL"
    else:
        action = "WAIT"

    if action == "BUY":
        entry_lo, entry_hi = close - 0.3 * atr, close + 0.1 * atr
        entry = close
        stop = min(close - 1.5 * atr, lv["s2"])
        stop = max(stop, close - 2.5 * atr)
        t1, t2 = close + 2 * atr, close + 3.5 * atr
    elif action == "SELL":
        entry_lo, entry_hi = close - 0.1 * atr, close + 0.3 * atr
        entry = close
        stop = max(close + 1.5 * atr, lv["r2"])
        stop = min(stop, close + 2.5 * atr)
        t1, t2 = close - 2 * atr, close - 3.5 * atr
    else:
        entry_lo = entry_hi = entry = close
        stop, t1, t2 = close - 1.5 * atr, close + 2 * atr, close + 3.5 * atr

    risk = abs(entry - stop)
    rr = abs(t1 - entry) / risk if risk else 0

    if action == "BUY":
        headline = "Looks good to buy for a short-term trade"
        why_not = "Skip if it opens sharply higher (gap up beyond the entry range)."
    elif action == "SELL":
        headline = "Weak - avoid buying; holders can book profit or tighten stop"
        why_not = "Short-selling is only for experienced intraday traders."
    else:
        headline = ("Signals are mixed - better to wait" if abs(s) < config.SIGNAL_THRESHOLD
                    else "Leaning one way, but evidence is weak - wait for confirmation")
        why_not = "Re-check after the next session's close."

    strength = min(abs(s) / 0.6, 1.0)
    return {"action": action, "headline": headline, "note": why_not, "entry": entry,
            "entry_lo": entry_lo, "entry_hi": entry_hi, "stop": stop, "t1": t1, "t2": t2,
            "rr": rr, "risk_pct": risk / close * 100, "strength": strength,
            "upside_pct": (t1 - entry) / entry * 100}


def position_size(capital: float, risk_pct: float, entry: float, stop: float) -> dict:
    """Shares to buy so that hitting the stop loses only risk_pct of capital."""
    per_share = abs(entry - stop)
    if per_share <= 0 or entry <= 0:
        return {"qty": 0, "invest": 0, "max_loss": 0}
    qty = math.floor(capital * risk_pct / 100 / per_share)
    qty = min(qty, math.floor(capital / entry))
    return {"qty": qty, "invest": qty * entry, "max_loss": qty * per_share}
