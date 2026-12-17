"""Background scanner for every NSE stock.

Downloads prices in chunks, computes chart signals, merges market-wide news,
and keeps a compact results table. Runs in a thread so the app stays usable.
"""
from __future__ import annotations

import threading
import time
import traceback
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

import config
from core import data, technical as ta, signals, decision, universe, events, news_radar as nr

IST = timezone(timedelta(hours=5, minutes=30))
CHUNK = 100
MIN_TRADED_CR = 1.0   # ₹ crore/day; below this a stock is "illiquid"


def _market_hours(now=None) -> bool:
    now = now or datetime.now(IST)
    t = now.hour * 60 + now.minute
    return now.weekday() < 5 and 9 * 60 + 15 <= t <= 15 * 60 + 40


def _summarise(sym: str, px: pd.DataFrame) -> dict | None:
    if px is None or len(px) < 60:
        return None
    d = ta.add_indicators(px)
    last = d.iloc[-1]
    if not np.isfinite(last["Close"]) or last["Close"] <= 0:
        return None
    tech = float(ta.technical_score_series(d).iloc[-1])
    lv = ta.levels(d)
    traded = float((d["Close"] * d["Volume"]).iloc[-20:].mean() / 1e7)  # ₹ crore/day
    hi52 = float(d["High"].iloc[-250:].max())
    lo52 = float(d["Low"].iloc[-250:].min())
    reasons = ta.explain_latest(d)
    return {
        "symbol": sym, "close": float(last["Close"]), "change_pct": float(last["Ret1"] * 100),
        "change5_pct": float(last["Ret5"] * 100) if pd.notna(last["Ret5"]) else 0.0,
        "change1m_pct": float((last["Close"] / d["Close"].iloc[-22] - 1) * 100) if len(d) > 22 else 0.0,
        "rsi": float(last["RSI"]), "tech_score": tech, "vol_ratio": float(last["VolRatio"]) if pd.notna(last["VolRatio"]) else 1.0,
        "traded_cr": traded, "hi52": hi52, "lo52": lo52, "off_high_pct": (last["Close"] / hi52 - 1) * 100,
        "breakout": bool(last["Close"] >= last["High20"] * 0.999),
        "above200": bool(pd.notna(last["SMA200"]) and last["Close"] > last["SMA200"]),
        "levels": lv, "reasons": reasons, "as_of": d.index[-1].date(),
    }


class Scanner:
    def __init__(self):
        self.lock = threading.Lock()
        self.thread: threading.Thread | None = None
        self.status = "idle"            # idle | running | done | error
        self.done = 0
        self.total = 0
        self.started: float | None = None
        self.finished: float | None = None
        self.results: pd.DataFrame | None = None     # last complete scan
        self.partial: list[dict] = []
        self.error = ""
        self.news_info = {"headlines": 0, "stocks": 0}
        self.hi: float | None = None    # score needed to be in today's top 10%
        self.lo: float | None = None

    def gate(self, v: dict, r: dict) -> dict:
        """Apply the same 'only the strongest 10%' rule used in the scan to a single stock."""
        if self.hi is None or v["action"] == "WAIT":
            return v
        backed = r.get("news_count", 0) > 0 and r.get("news_score", 0) * r["score"] > 0
        if backed:
            return v
        if v["action"] == "BUY" and r["score"] < self.hi:
            return dict(v, action="WAIT", headline="Positive, but not among today's strongest setups")
        if v["action"] == "SELL" and r["score"] > self.lo:
            return dict(v, action="WAIT", headline="Weak, but not among today's weakest stocks")
        return v

    # -- control ---------------------------------------------------------
    def stale(self) -> bool:
        if self.finished is None:
            return True
        age = time.time() - self.finished
        return age > (45 * 60 if _market_hours() else 6 * 3600)

    def ensure(self, force: bool = False):
        with self.lock:
            if self.status == "running":
                return
            if force or self.stale():
                self.status = "running"
                self.thread = threading.Thread(target=self._run, daemon=True)
                self.thread.start()

    def progress(self) -> float:
        return self.done / self.total if self.total else 0.0

    # -- work --------------------------------------------------------------
    def _run(self):
        try:
            self.started = time.time()
            uni = universe.load()
            events.register_universe(uni)
            syms = list(uni["symbol"])
            self.total, self.done, self.partial = len(syms), 0, []
            for i in range(0, len(syms), CHUNK):
                chunk = syms[i:i + CHUNK]
                prices = data.get_many_prices(chunk, "1y", allow_fallback=False)
                for s in chunk:
                    try:
                        row = _summarise(s, prices.get(s))
                        if row:
                            self.partial.append(row)
                    except Exception:
                        pass
                self.done = min(i + CHUNK, len(syms))
                if not data.DEMO:
                    time.sleep(0.8)  # be gentle with Yahoo
            news = self._news()
            self.results = self._combine(pd.DataFrame(self.partial), news, uni)
            self.finished = time.time()
            self.status = "done"
        except Exception:
            self.error = traceback.format_exc(limit=3)
            self.status = "error" if self.results is None else "done"

    def _news(self) -> pd.DataFrame:
        try:
            r = nr.analyse(nr.collect([]))
            st = r["stocks"]
            self.news_info = {"headlines": len(r["feed"]), "stocks": len(st)}
            return st
        except Exception:
            return pd.DataFrame()

    def _combine(self, df: pd.DataFrame, news: pd.DataFrame, uni: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        try:
            mood = signals.market_mood({k: data.get_prices(v, "1y") for k, v in
                                        {"Nifty 50": "^NSEI", "India VIX": "^INDIAVIX"}.items()}, [])
            bias = mood["score"]
        except Exception:
            bias = 0.0
        nmap = {r["symbol"]: r for _, r in news.iterrows()} if not news.empty else {}
        ind = dict(zip(uni["symbol"], uni["industry"]))
        rows = []
        for _, r in df.iterrows():
            n = nmap.get(r["symbol"])
            ns = float(n["score"]) if n is not None else 0.0
            nc = int(n["headlines"]) if n is not None else 0
            score = (config.WEIGHT_TECHNICAL * r["tech_score"] + config.WEIGHT_NEWS * ns) if nc else r["tech_score"]
            score = float(np.clip(score + 0.1 * bias, -1, 1))
            agree = nc == 0 or np.sign(ns) == np.sign(r["tech_score"])
            conf = min(abs(score) / 0.6, 1) * (1 if agree else 0.6)
            reasons = list(r["reasons"])
            if nc:
                reasons.append((f"In the news: {nc} headline(s), tone {'positive' if ns > 0.15 else 'negative' if ns < -0.15 else 'mixed'}"
                                + (f" ({', '.join(n['events'][:2])})" if n["events"] else ""),
                                1 if ns > 0.15 else -1 if ns < -0.15 else 0))
            rec = {**r.to_dict(), "news_score": ns, "news_count": nc, "score": score,
                   "signal": signals.classify(score),
                   "confidence": "High" if conf > 0.66 else "Medium" if conf > 0.33 else "Low",
                   "reasons": reasons, "industry": ind.get(r["symbol"]) if isinstance(ind.get(r["symbol"]), str) and ind.get(r["symbol"]) else "Other",
                   "liquid": r["traded_cr"] >= MIN_TRADED_CR and r["close"] >= 10,
                   "news_top": (n["top"] if n is not None else [])}
            v = decision.verdict(rec)
            # Illiquid stocks never get BUY - prices are easy to move and hard to exit
            if not rec["liquid"] and v["action"] == "BUY":
                v["action"], v["headline"] = "WAIT", "Too thinly traded for a reliable signal"
            rec["v"] = v
            rec["action"] = v["action"]
            rows.append(rec)
        out = pd.DataFrame(rows)
        # Keep BUY/SELL selective: only the strongest ~10% each side (news-backed calls always qualify)
        liq = out[out["liquid"]]["score"]
        if len(liq) > 50:
            hi, lo = liq.quantile(0.90), liq.quantile(0.10)
            self.hi, self.lo = float(hi), float(lo)
            for i, r in out.iterrows():
                backed = r["news_count"] > 0 and r["news_score"] * r["score"] > 0
                if (r["action"] == "BUY" and r["score"] < hi and not backed) or \
                        (r["action"] == "SELL" and r["score"] > lo and not backed):
                    v = dict(r["v"], action="WAIT", headline="Positive, but not among today's strongest setups"
                             if r["action"] == "BUY" else "Weak, but not among today's weakest stocks")
                    out.at[i, "v"] = v
                    out.at[i, "action"] = "WAIT"
        return out


_scanner: Scanner | None = None
_lock = threading.Lock()


def get() -> Scanner:
    global _scanner
    with _lock:
        if _scanner is None:
            _scanner = Scanner()
    return _scanner


PRESETS = {
    "All": None,
    "Top buy setups": lambda d: d[(d["action"] == "BUY")].sort_values("score", ascending=False),
    "Breakouts (20-day high + volume)": lambda d: d[d["breakout"] & (d["vol_ratio"] >= 1.5)]
        .sort_values("vol_ratio", ascending=False),
    "Oversold in uptrend (RSI < 35)": lambda d: d[(d["rsi"] < 35) & d["above200"]].sort_values("rsi"),
    "Near 52-week high": lambda d: d[d["off_high_pct"] >= -3].sort_values("off_high_pct", ascending=False),
    "Volume spike today": lambda d: d[d["vol_ratio"] >= 2.5].sort_values("vol_ratio", ascending=False),
    "In the news": lambda d: d[d["news_count"] > 0].sort_values("news_score", key=abs, ascending=False),
    "Weak / avoid": lambda d: d[d["action"] == "SELL"].sort_values("score"),
    "Top gainers today": lambda d: d.sort_values("change_pct", ascending=False),
    "Top losers today": lambda d: d.sort_values("change_pct"),
}
