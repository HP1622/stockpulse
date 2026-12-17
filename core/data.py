"""Price and news fetching. Set STOCKPULSE_DEMO=1 to use simulated data offline."""
from __future__ import annotations

import os
import time
import hashlib
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

import numpy as np
import pandas as pd

import config

DEMO = os.environ.get("STOCKPULSE_DEMO", "0") == "1"

_cache: dict[str, tuple[float, object]] = {}


def _cached(key: str, fn, minutes: float = config.CACHE_MINUTES):
    now = time.time()
    hit = _cache.get(key)
    if hit and now - hit[0] < minutes * 60:
        return hit[1]
    val = fn()
    _cache[key] = (now, val)
    return val


def yahoo_symbol(symbol: str) -> str:
    """'RELIANCE' -> 'RELIANCE.NS'; leaves '^NSEI', 'INR=X' etc. alone."""
    if symbol.startswith("^") or "=" in symbol or symbol.endswith((".NS", ".BO")):
        return symbol
    return f"{symbol}.NS"


# --------------------------------------------------------------------------
# Prices
# --------------------------------------------------------------------------
def _demo_prices(symbol: str, days: int = 500) -> pd.DataFrame:
    seed = int(hashlib.md5(symbol.encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=days)
    drift = rng.normal(0.0004, 0.0004)
    rets = rng.normal(drift, 0.016, days)
    # add a regime so trends exist
    rets += np.sin(np.linspace(0, rng.uniform(3, 9), days)) * 0.002
    close = rng.uniform(200, 3500) * np.exp(np.cumsum(rets))
    high = close * (1 + np.abs(rng.normal(0, 0.008, days)))
    low = close * (1 - np.abs(rng.normal(0, 0.008, days)))
    open_ = np.r_[close[0], close[:-1]] * (1 + rng.normal(0, 0.004, days))
    vol = rng.lognormal(14, 0.4, days)
    if symbol == "^INDIAVIX":
        close = 12 + 4 * np.abs(np.sin(np.linspace(0, 6, days))) + rng.normal(0, 0.5, days)
        high, low, open_ = close * 1.03, close * 0.97, close
    return pd.DataFrame({"Open": open_, "High": high, "Low": low, "Close": close, "Volume": vol}, index=idx)


def get_prices(symbol: str, period: str = config.PRICE_HISTORY) -> pd.DataFrame:
    """Daily OHLCV. Empty DataFrame if unavailable."""
    ysym = yahoo_symbol(symbol)
    if DEMO:
        return _demo_prices(ysym)

    def fetch():
        import yfinance as yf
        df = None
        for attempt in range(2):
            try:
                df = yf.Ticker(ysym).history(period=period, interval="1d", auto_adjust=True)
                if df is not None and not df.empty:
                    break
            except Exception:
                time.sleep(1.5)
        if df is None or df.empty:
            return pd.DataFrame()
        df.index = pd.to_datetime(df.index).tz_localize(None)
        return df[["Open", "High", "Low", "Close", "Volume"]].dropna(subset=["Close"])

    return _cached(f"px:{ysym}:{period}", fetch)


def _extract(raw: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Pull one ticker's OHLCV out of a yf.download frame (handles both column layouts)."""
    cols = ["Open", "High", "Low", "Close", "Volume"]
    if raw is None or raw.empty:
        return pd.DataFrame()
    if isinstance(raw.columns, pd.MultiIndex):
        lv0, lv1 = raw.columns.get_level_values(0), raw.columns.get_level_values(1)
        if ticker in set(lv0):
            df = raw[ticker]
        elif ticker in set(lv1):
            df = raw.xs(ticker, axis=1, level=1)
        else:
            return pd.DataFrame()
    else:
        df = raw
    if not set(cols) <= set(df.columns):
        return pd.DataFrame()
    df = df[cols].dropna(subset=["Close"])
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


def get_many_prices(symbols: list[str], period: str = config.PRICE_HISTORY,
                    allow_fallback: bool = True) -> dict[str, pd.DataFrame]:
    """Batch download (fast), with per-stock fallback for anything the batch missed."""
    if DEMO:
        return {s: _demo_prices(yahoo_symbol(s)) for s in symbols}

    def fetch():
        import yfinance as yf
        tickers = [yahoo_symbol(s) for s in symbols]
        out: dict[str, pd.DataFrame] = {}
        raw = None
        for attempt in range(2):
            try:
                raw = yf.download(tickers, period=period, interval="1d", auto_adjust=True,
                                  group_by="ticker", progress=False, threads=True)
                break
            except Exception:
                time.sleep(2)
        for s, t in zip(symbols, tickers):
            try:
                df = _extract(raw, t)
                if len(df) > 5:
                    out[s] = df
            except Exception:
                continue
        missing = [s for s in symbols if s not in out] if allow_fallback else []
        for s in missing[:15]:  # don't hammer Yahoo if everything failed
            df = get_prices(s, period)
            if len(df) > 5:
                out[s] = df
        return out

    if not allow_fallback:  # full-market scan: don't keep thousands of frames in memory
        return fetch()
    return _cached(f"many:{','.join(symbols)}:{period}", fetch)


# --------------------------------------------------------------------------
# News
# --------------------------------------------------------------------------
_DEMO_HEADLINES = [
    ("{n} shares surge after strong quarterly profit beats estimates", 6),
    ("{n} wins large order, brokerages upgrade target price", 10),
    ("{n} announces share buyback at premium", 20),
    ("{n} stock slips as margins come under pressure", 8),
    ("Analysts downgrade {n} citing weak demand outlook", 14),
    ("{n} faces regulatory probe over disclosure lapses", 30),
    ("{n} trades flat ahead of board meeting", 40),
    ("FII selling weighs on {n}; stock hits 52-week low", 50),
    ("{n} posts record revenue, raises guidance", 60),
]


def _demo_news(query: str) -> list[dict]:
    seed = int(hashlib.md5(query.encode()).hexdigest()[:8], 16)
    rng = np.random.default_rng(seed)
    picks = rng.choice(len(_DEMO_HEADLINES), size=rng.integers(3, 7), replace=False)
    now = datetime.now(timezone.utc)
    return [{
        "title": _DEMO_HEADLINES[i][0].format(n=query),
        "source": "Demo feed",
        "link": "",
        "published": now - timedelta(hours=float(_DEMO_HEADLINES[i][1])),
    } for i in picks]


def _parse_feed(url: str, default_source: str = "") -> list[dict]:
    import feedparser
    import requests
    try:
        r = requests.get(url, timeout=12, headers={"User-Agent": "Mozilla/5.0 StockPulse/1.0"})
        feed = feedparser.parse(r.content)
    except Exception:
        return []
    items = []
    for e in feed.entries:
        ts = e.get("published_parsed") or e.get("updated_parsed")
        published = datetime(*ts[:6], tzinfo=timezone.utc) if ts else datetime.now(timezone.utc)
        src = default_source
        if "source" in e and hasattr(e.source, "get"):
            src = e.source.get("title", src)
        title = e.get("title", "").strip()
        # Google News appends " - Publisher"; strip it for cleaner sentiment.
        if " - " in title and "news.google" in url:
            title, _, pub = title.rpartition(" - ")
            src = src or pub
        if title:
            items.append({"title": title, "source": src, "link": e.get("link", ""), "published": published})
    return items


def get_stock_news(symbol: str) -> list[dict]:
    """Recent headlines for a stock from Google News (aggregates ET, Mint, BS, Moneycontrol...)."""
    name = config.NEWS_NAMES.get(symbol, symbol)
    if DEMO:
        return _demo_news(name)
    q = quote_plus(f'"{name}" share OR stock when:3d')
    url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
    return _cached(f"news:{symbol}", lambda: _dedupe(_parse_feed(url)))


def search_news(query: str, days: int = 2) -> list[dict]:
    """Google News search (India edition) for any phrase."""
    if DEMO:
        seed = int(hashlib.md5(query.encode()).hexdigest()[:8], 16)
        rng = np.random.default_rng(seed)
        names = list(config.NEWS_NAMES.values())
        picks = rng.choice(len(names), size=4, replace=False)
        return [h for i in picks for h in _demo_news(names[i])[:2]]
    q = quote_plus(f"{query} when:{days}d")
    url = f"https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
    return _cached(f"gnews:{query}:{days}", lambda: _dedupe(_parse_feed(url)))


def get_market_news() -> list[dict]:
    if DEMO:
        now = datetime.now(timezone.utc)
        macro = ["Crude oil prices surge 3% on supply worries", "Rupee hits record low against dollar",
                 "RBI cuts repo rate by 25 bps, signals more easing", "FIIs sell Rs 3,200 crore in cash market"]
        return [{"title": t, "source": "Demo feed", "link": "", "published": now - timedelta(hours=5 + 7 * i)}
                for i, t in enumerate(macro)] + _demo_news("Nifty") + _demo_news("Sensex")

    def fetch():
        items = []
        for name, url in config.MARKET_NEWS_FEEDS.items():
            items += _parse_feed(url, name)
        return _dedupe(items)

    return _cached("news:market", fetch)


def _dedupe(items: list[dict]) -> list[dict]:
    seen, out = set(), []
    for it in sorted(items, key=lambda x: x["published"], reverse=True):
        key = it["title"].lower()[:70]
        if key not in seen:
            seen.add(key)
            out.append(it)
    return out
