"""Combine technicals + news into a signal, backtest it, and grade past signals."""
from __future__ import annotations

import sqlite3
from datetime import date

import numpy as np
import pandas as pd

import config
from core import technical as ta
from core import sentiment as snt


def classify(score: float) -> str:
    if score >= config.STRONG_THRESHOLD:
        return "Strong bullish"
    if score >= config.SIGNAL_THRESHOLD:
        return "Bullish"
    if score <= -config.STRONG_THRESHOLD:
        return "Strong bearish"
    if score <= -config.SIGNAL_THRESHOLD:
        return "Bearish"
    return "Neutral"


def direction(signal: str) -> int:
    return 1 if "ullish" in signal else -1 if "earish" in signal else 0


def backtest(d: pd.DataFrame, horizon: int = 1) -> dict:
    """How often the technical score alone called the next `horizon`-day direction.

    Only days with a non-neutral score count. Compare against 'base rate' (how often
    the stock simply went up) to see if the signal adds anything.
    """
    score = ta.technical_score_series(d)
    fwd = d["Close"].shift(-horizon) / d["Close"] - 1
    df = pd.DataFrame({"s": score, "f": fwd}).dropna().iloc[200:]  # need SMA200 warm-up
    active = df[df["s"].abs() >= config.SIGNAL_THRESHOLD]
    if len(active) < 20:
        return {"trades": len(active), "hit_rate": np.nan, "base_rate": np.nan}
    hits = (np.sign(active["s"]) == np.sign(active["f"])).mean()
    base_up = (df["f"] > 0).mean()
    # base rate = accuracy of always guessing the more common direction
    base = max(base_up, 1 - base_up)
    return {"trades": int(len(active)), "hit_rate": float(hits), "base_rate": float(base),
            "avg_move_when_bull": float(active[active["s"] > 0]["f"].mean() * 100),
            "avg_move_when_bear": float(active[active["s"] < 0]["f"].mean() * 100)}


def analyze(symbol: str, prices: pd.DataFrame, news: list[dict] | None,
            market_bias: float = 0.0) -> dict | None:
    if prices is None or len(prices) < 60:
        return None
    d = ta.add_indicators(prices)
    tech = float(ta.technical_score_series(d).iloc[-1])
    news_agg = snt.aggregate(news or [])
    w_news = config.WEIGHT_NEWS if news_agg["count"] else 0.0
    w_tech = 1 - w_news
    raw = w_tech * tech + w_news * news_agg["score"]
    # small nudge from the overall market mood (stocks tend to move with Nifty)
    score = float(np.clip(raw + 0.1 * market_bias, -1, 1))
    sig = classify(score)

    # Confidence: strength of score + whether tech and news agree
    agree = np.sign(tech) == np.sign(news_agg["score"]) or news_agg["count"] == 0
    conf = min(abs(score) / 0.6, 1.0) * (1.0 if agree else 0.6)
    conf_label = "High" if conf > 0.66 else "Medium" if conf > 0.33 else "Low"

    reasons = ta.explain_latest(d)
    if news_agg["count"]:
        reasons.append((f"News tone over last {config.NEWS_LOOKBACK_HOURS}h: "
                        f"{snt.label(news_agg['score'])} ({news_agg['count']} headlines)",
                        int(np.sign(news_agg["score"])) if abs(news_agg["score"]) >= 0.15 else 0))
    else:
        reasons.append(("No recent news found - signal is technicals only", 0))
    if not agree:
        reasons.append(("Technicals and news disagree - lower confidence", 0))

    lv = ta.levels(d)
    last = d.iloc[-1]
    return {
        "symbol": symbol,
        "close": float(last["Close"]),
        "change_pct": float(last["Ret1"] * 100),
        "change5_pct": float(last["Ret5"] * 100),
        "rsi": float(last["RSI"]),
        "tech_score": tech,
        "news_score": news_agg["score"],
        "news_count": news_agg["count"],
        "score": score,
        "signal": sig,
        "confidence": conf_label,
        "reasons": reasons,
        "levels": lv,
        "news": news_agg["items"],
        "data": d,
        "as_of": d.index[-1].date(),
    }


def market_mood(market: dict[str, pd.DataFrame], news: list[dict]) -> dict:
    """Overall market bias in [-1, 1] from Nifty technicals, VIX, global cues and news."""
    parts, notes = [], []
    nifty = market.get("Nifty 50")
    if nifty is not None and len(nifty) > 60:
        nd = ta.add_indicators(nifty)
        t = float(ta.technical_score_series(nd).iloc[-1])
        parts.append(("Nifty technicals", t, 0.45))
    vix = market.get("India VIX")
    if vix is not None and len(vix) > 5:
        v, v5 = vix["Close"].iloc[-1], vix["Close"].iloc[-6]
        chg = v / v5 - 1
        parts.append(("India VIX trend", float(np.clip(-chg * 4, -1, 1)), 0.15))
        notes.append(f"India VIX at {v:.1f} ({'rising' if chg > 0 else 'falling'} over 5 days)")
    glob = []
    for k in ("S&P 500", "Nasdaq"):
        g = market.get(k)
        if g is not None and len(g) > 2:
            glob.append(g["Close"].pct_change().iloc[-1])
    if glob:
        gm = float(np.mean(glob))
        parts.append(("Overnight US markets", float(np.clip(gm * 50, -1, 1)), 0.15))
        notes.append(f"US markets last session: {gm * 100:+.2f}%")
    crude = market.get("Crude oil")
    if crude is not None and len(crude) > 5:
        cc = crude["Close"].iloc[-1] / crude["Close"].iloc[-6] - 1
        # rising crude is a headwind for India
        parts.append(("Crude oil (5-day)", float(np.clip(-cc * 8, -1, 1)), 0.05))
        notes.append(f"Crude oil {cc * 100:+.1f}% over 5 days")
    agg = snt.aggregate(news)
    if agg["count"]:
        parts.append(("Market news tone", agg["score"], 0.20))
    if not parts:
        return {"score": 0.0, "parts": [], "notes": ["Market data unavailable"], "label": "Neutral"}
    tw = sum(w for _, _, w in parts)
    score = sum(s * w for _, s, w in parts) / tw
    return {"score": float(score), "parts": parts, "notes": notes, "label": classify(score),
            "news": agg["items"]}


# --------------------------------------------------------------------------
# Signal log: lets the app grade itself on real outcomes
# --------------------------------------------------------------------------
def _db():
    con = sqlite3.connect(config.DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS signals (
        as_of TEXT, symbol TEXT, signal TEXT, score REAL, close REAL,
        next_close REAL, outcome TEXT, PRIMARY KEY (as_of, symbol))""")
    return con


def log_signals(results: list[dict]) -> None:
    con = _db()
    with con:
        for r in results:
            con.execute("INSERT OR IGNORE INTO signals (as_of, symbol, signal, score, close) VALUES (?,?,?,?,?)",
                        (str(r["as_of"]), r["symbol"], r["signal"], r["score"], r["close"]))
    con.close()


def grade_signals(prices: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Fill in next-day outcomes for logged signals, return the full log."""
    con = _db()
    log = pd.read_sql("SELECT * FROM signals", con)
    with con:
        for _, row in log[log["outcome"].isna()].iterrows():
            px = prices.get(row["symbol"])
            if px is None:
                continue
            after = px[px.index.date > date.fromisoformat(row["as_of"])]
            if after.empty:
                continue
            nxt = float(after["Close"].iloc[0])
            dirn = direction(row["signal"])
            move = np.sign(nxt - row["close"])
            outcome = "neutral" if dirn == 0 else ("hit" if move == dirn else "miss")
            con.execute("UPDATE signals SET next_close=?, outcome=? WHERE as_of=? AND symbol=?",
                        (nxt, outcome, row["as_of"], row["symbol"]))
    log = pd.read_sql("SELECT * FROM signals ORDER BY as_of DESC", con)
    con.close()
    return log
