"""Technical indicators and a vectorised technical score (-1..+1)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def add_indicators(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    c = d["Close"]
    d["SMA20"] = c.rolling(20).mean()
    d["SMA50"] = c.rolling(50).mean()
    d["SMA200"] = c.rolling(200).mean()
    d["EMA12"] = c.ewm(span=12, adjust=False).mean()
    d["EMA26"] = c.ewm(span=26, adjust=False).mean()
    d["MACD"] = d["EMA12"] - d["EMA26"]
    d["MACD_signal"] = d["MACD"].ewm(span=9, adjust=False).mean()
    d["MACD_hist"] = d["MACD"] - d["MACD_signal"]

    delta = c.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / 14, adjust=False).mean()
    rs = gain / loss.replace(0, np.nan)
    d["RSI"] = (100 - 100 / (1 + rs)).fillna(50)

    std20 = c.rolling(20).std()
    d["BB_upper"] = d["SMA20"] + 2 * std20
    d["BB_lower"] = d["SMA20"] - 2 * std20
    d["BB_pos"] = (c - d["BB_lower"]) / (d["BB_upper"] - d["BB_lower"])  # 0..1

    tr = pd.concat([d["High"] - d["Low"], (d["High"] - c.shift()).abs(),
                    (d["Low"] - c.shift()).abs()], axis=1).max(axis=1)
    d["ATR"] = tr.ewm(alpha=1 / 14, adjust=False).mean()
    d["VolRatio"] = d["Volume"] / d["Volume"].rolling(20).mean()
    d["Ret1"] = c.pct_change()
    d["Ret5"] = c.pct_change(5)
    d["High20"] = d["High"].rolling(20).max()
    d["Low20"] = d["Low"].rolling(20).min()
    return d


def component_scores(d: pd.DataFrame) -> pd.DataFrame:
    """Each component in [-1, 1], computed for every row (enables backtests)."""
    c = d["Close"]
    s = pd.DataFrame(index=d.index)
    # Trend: position vs moving averages
    s["trend"] = (np.sign(c - d["SMA20"]) * 0.4 + np.sign(c - d["SMA50"]) * 0.35
                  + np.sign(d["SMA50"] - d["SMA200"]).fillna(0) * 0.25)
    # Momentum: MACD histogram normalised by ATR
    s["macd"] = np.tanh(d["MACD_hist"] / (d["ATR"] * 0.25)).fillna(0)
    # RSI: mean-reversion at extremes, momentum in the middle band
    rsi = d["RSI"]
    s["rsi"] = np.select(
        [rsi < 30, rsi > 70],
        [(30 - rsi) / 30 + 0.3, -((rsi - 70) / 30 + 0.3)],
        default=(rsi - 50) / 40,
    ).clip(-1, 1)
    # Bollinger: stretched far beyond bands tends to snap back
    s["bollinger"] = (-(d["BB_pos"] - 0.5) * 1.2).clip(-1, 1).fillna(0)
    # Volume confirms the direction of the day's move
    s["volume"] = (np.sign(d["Ret1"]) * np.tanh((d["VolRatio"] - 1).clip(lower=0))).fillna(0)
    return s


WEIGHTS = {"trend": 0.30, "macd": 0.25, "rsi": 0.20, "bollinger": 0.10, "volume": 0.15}


def technical_score_series(d: pd.DataFrame) -> pd.Series:
    comp = component_scores(d)
    return sum(comp[k] * w for k, w in WEIGHTS.items()).clip(-1, 1)


def explain_latest(d: pd.DataFrame) -> list[tuple[str, int]]:
    """Plain-language reasons. Each is (text, direction) with direction +1/-1/0."""
    r = d.iloc[-1]
    prev = d.iloc[-2]
    out: list[tuple[str, int]] = []
    c = r["Close"]
    if c > r["SMA20"] and c > r["SMA50"]:
        out.append(("Price is above its 20- and 50-day averages (uptrend)", 1))
    elif c < r["SMA20"] and c < r["SMA50"]:
        out.append(("Price is below its 20- and 50-day averages (downtrend)", -1))
    else:
        out.append(("Price is between its 20- and 50-day averages (no clear trend)", 0))
    if pd.notna(r["SMA200"]):
        if r["SMA50"] > r["SMA200"] and prev["SMA50"] <= prev["SMA200"]:
            out.append(("Golden cross today: 50-day average crossed above 200-day", 1))
        elif r["SMA50"] < r["SMA200"] and prev["SMA50"] >= prev["SMA200"]:
            out.append(("Death cross today: 50-day average crossed below 200-day", -1))
    if r["MACD_hist"] > 0 and prev["MACD_hist"] <= 0:
        out.append(("MACD just turned positive (fresh upward momentum)", 1))
    elif r["MACD_hist"] < 0 and prev["MACD_hist"] >= 0:
        out.append(("MACD just turned negative (fresh downward momentum)", -1))
    elif r["MACD_hist"] > 0:
        out.append(("MACD momentum is positive", 1))
    else:
        out.append(("MACD momentum is negative", -1))
    rsi = r["RSI"]
    if rsi < 30:
        out.append((f"RSI {rsi:.0f}: oversold, a bounce is more likely", 1))
    elif rsi > 70:
        out.append((f"RSI {rsi:.0f}: overbought, a pullback is more likely", -1))
    else:
        out.append((f"RSI {rsi:.0f}: neutral zone", 0))
    if c >= r["High20"] * 0.999:
        out.append(("Closing at a 20-day high (breakout)", 1))
    elif c <= r["Low20"] * 1.001:
        out.append(("Closing at a 20-day low (breakdown)", -1))
    if r["VolRatio"] > 1.5:
        dirn = 1 if r["Ret1"] > 0 else -1
        out.append((f"Volume {r['VolRatio']:.1f}x normal on a {'up' if dirn > 0 else 'down'} day", dirn))
    return out


def levels(d: pd.DataFrame) -> dict:
    """Support/resistance and ATR-based stop/target for the next sessions."""
    r = d.iloc[-1]
    piv = (r["High"] + r["Low"] + r["Close"]) / 3
    return {
        "close": r["Close"],
        "pivot": piv,
        "r1": 2 * piv - r["Low"], "s1": 2 * piv - r["High"],
        "r2": piv + (r["High"] - r["Low"]), "s2": piv - (r["High"] - r["Low"]),
        "atr": r["ATR"],
        "atr_pct": r["ATR"] / r["Close"] * 100,
        "high20": r["High20"], "low20": r["Low20"],
    }
