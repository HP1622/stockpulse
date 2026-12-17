"""Cached data loaders shared by all pages (cache is shared across visits)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import streamlit as st

import config
from core import data, signals, decision, news_radar as nr

TTL = config.CACHE_MINUTES * 60


@st.cache_data(ttl=TTL, show_spinner=False)
def market():
    px = {name: data.get_prices(t, "2y") for name, t in config.MARKET_TICKERS.items()}
    news = data.get_market_news()
    mood = signals.market_mood(px, news)
    return px, news, mood


@st.cache_data(ttl=TTL, show_spinner=False)
def scan(symbols: tuple[str, ...], with_news: bool = True):
    _, _, mood = market()
    prices = data.get_many_prices(list(symbols))
    news = {}
    if with_news:
        with ThreadPoolExecutor(max_workers=10) as ex:
            for s, n in zip(symbols, ex.map(_safe_news, symbols)):
                news[s] = n
    out = []
    for s in symbols:
        r = signals.analyze(s, prices.get(s), news.get(s), mood["score"])
        if not r:
            continue
        bt = signals.backtest(r["data"], 1)
        edge = None if np.isnan(bt["hit_rate"]) else bt["hit_rate"] - bt["base_rate"]
        v = decision.verdict(r, edge)
        r = {k: val for k, val in r.items() if k != "data"}  # keep cache small
        out.append({"r": r, "v": v, "bt": bt})
    try:
        signals.log_signals([x["r"] for x in out])
    except Exception:
        pass
    return out


def _safe_news(sym):
    try:
        return data.get_stock_news(sym)
    except Exception:
        return []


@st.cache_data(ttl=TTL, show_spinner=False)
def stock(symbol: str):
    _, _, mood = market()
    px = data.get_prices(symbol, "5y")
    r = signals.analyze(symbol, px, _safe_news(symbol), mood["score"])
    if not r:
        return None
    bt1, bt5 = signals.backtest(r["data"], 1), signals.backtest(r["data"], 5)
    edge = None if np.isnan(bt1["hit_rate"]) else bt1["hit_rate"] - bt1["base_rate"]
    v = decision.verdict(r, edge)
    try:
        signals.log_signals([r])
    except Exception:
        pass
    return {"r": r, "v": v, "bt1": bt1, "bt5": bt5}


@st.cache_data(ttl=TTL, show_spinner=False)
def radar(symbols: tuple[str, ...]):
    return nr.analyse(nr.collect(list(symbols)))


# ---------------------------------------------------------------------------
# Full market (every NSE stock), scanned in the background
# ---------------------------------------------------------------------------
from core import fullscan, universe  # noqa: E402


@st.cache_resource
def _scanner():
    return fullscan.get()


def full():
    """Start/refresh the background scan if needed and return the scanner."""
    sc = _scanner()
    sc.ensure()
    return sc


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def all_symbols() -> list[str]:
    try:
        df = universe.load()
        from core import events
        events.register_universe(df)
        return sorted(df["symbol"].astype(str))
    except Exception:
        return list(config.NIFTY50)


def ensure_names():
    """Names live in module memory; reload after a server restart."""
    if not config.EXTRA_NAMES:
        try:
            universe.load()
        except Exception:
            pass


@st.fragment(run_every=4)
def scan_progress():
    sc = _scanner()
    if sc.status == "running":
        st.session_state["_scan_seen_running"] = True
        frac = sc.progress()
        label = ("Fetching the list of NSE stocks..." if sc.total == 0 else
                 f"Scanning all NSE stocks · {sc.done:,} of {sc.total:,}" if sc.done < sc.total else
                 "Matching today's news to every company...")
        st.progress(frac, text=label)
    elif st.session_state.pop("_scan_seen_running", False):
        st.rerun(scope="app")
