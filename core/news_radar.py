"""News Radar: scan all market news, map it to stocks and sectors, rank by impact."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import numpy as np
import pandas as pd

import config
from core import data, events, sentiment

# Searches that surface market-moving, stock-specific news across all companies.
EVENT_QUERIES = [
    "stocks to watch today NSE",
    "shares upgrade target price brokerage",
    "shares downgrade target cut brokerage",
    "bags order shares NSE",
    "quarterly results beats estimates shares",
    "profit falls shares results",
    "SEBI probe OR penalty OR raid shares",
    "block deal stake sale shares",
    "USFDA approval OR warning letter pharma shares",
    "buyback OR dividend announced shares",
]

MACRO_QUERIES = [
    "RBI repo rate", "crude oil price India", "rupee dollar", "FII DII flows",
    "US Fed rates markets", "GST council",
]


def collect(extra_symbols: list[str] | None = None) -> list[dict]:
    """All headlines from market feeds, event searches and (optionally) per-stock searches."""
    jobs = [("feed", None)] + [("q", q) for q in EVENT_QUERIES + MACRO_QUERIES]
    jobs += [("sym", s) for s in (extra_symbols or [])]

    def run(job):
        kind, arg = job
        try:
            if kind == "feed":
                return data.get_market_news()
            if kind == "q":
                return data.search_news(arg)
            return data.get_stock_news(arg)
        except Exception:
            return []

    with ThreadPoolExecutor(max_workers=8) as ex:
        batches = list(ex.map(run, jobs))
    return data._dedupe([h for b in batches for h in b])


def analyse(headlines: list[dict], now: datetime | None = None) -> dict:
    now = now or datetime.now(timezone.utc)
    rows = []
    for h in headlines:
        age = (now - h["published"]).total_seconds() / 3600
        if age > config.NEWS_LOOKBACK_HOURS or age < -1:
            continue
        t = h["title"]
        evs = events.detect_events(t)
        rows.append({**h, "age_hours": age, "score": sentiment.score_headline(t),
                     "events": [e[0] for e in evs], "event_dir": int(np.sign(sum(d for _, d, _ in evs))),
                     "stocks": events.find_stocks(t), "macro": events.macro_effects(t)})
    feed = pd.DataFrame(rows)
    if feed.empty:
        return {"feed": feed, "stocks": pd.DataFrame(), "sectors": pd.DataFrame()}

    # ---- sector outlook from macro headlines --------------------------------
    sec_num: dict[str, float] = {}
    sec_why: dict[str, list[str]] = {}
    for _, r in feed.iterrows():
        w = 0.5 ** (r["age_hours"] / config.NEWS_HALF_LIFE_HOURS)
        for name, eff in r["macro"]:
            for sec, d in eff.items():
                sec_num[sec] = sec_num.get(sec, 0) + d * w
                sec_why.setdefault(sec, [])
                if name not in sec_why[sec]:
                    sec_why[sec].append(name)
    sectors = pd.DataFrame([{"Sector": s, "Score": float(np.tanh(v)), "Drivers": ", ".join(sec_why[s])}
                            for s, v in sec_num.items()])
    if not sectors.empty:
        sectors["Outlook"] = sectors["Score"].map(lambda x: "Tailwind" if x > 0.2 else "Headwind" if x < -0.2 else "Mixed")
        sectors = sectors.sort_values("Score", ascending=False)
    sector_of = {sym: sec for sec, syms in events.SECTORS.items() for sym in syms}
    sec_score = dict(zip(sectors["Sector"], sectors["Score"])) if not sectors.empty else {}

    # ---- per-stock aggregation -------------------------------------------
    per: dict[str, dict] = {}
    for _, r in feed.iterrows():
        if not r["stocks"]:
            continue
        # list-style headlines ("Stocks to watch: A, B, C") say little about each stock
        share = 1 / len(r["stocks"])
        w = 0.5 ** (r["age_hours"] / config.NEWS_HALF_LIFE_HOURS) * share
        if abs(r["score"]) < 0.05:
            w *= 0.3
        for sym in r["stocks"]:
            p = per.setdefault(sym, {"num": 0.0, "den": 0.0, "n": 0, "events": [], "heads": []})
            p["num"] += r["score"] * w
            p["den"] += w
            p["n"] += 1
            p["events"] += [e for e in r["events"] if e not in p["events"]]
            p["heads"].append((abs(r["score"]) * w, r["title"], r["source"], r["link"], r["score"], r["age_hours"]))
    out = []
    for sym, p in per.items():
        news = p["num"] / p["den"] if p["den"] else 0
        news *= p["n"] / (p["n"] + 1.5)  # little evidence -> pull to neutral
        sec = sector_of.get(sym)
        tail = sec_score.get(sec, 0.0) * 0.25
        total = float(np.clip(news + tail, -1, 1))
        heads = sorted(p["heads"], reverse=True)
        out.append({"symbol": sym, "news_score": float(news), "sector": sec or "-", "sector_effect": tail,
                    "score": total, "headlines": p["n"], "events": p["events"],
                    "top": [{"title": h[1], "source": h[2], "link": h[3], "score": h[4], "age": h[5]} for h in heads[:4]]})
    stocks = pd.DataFrame(out)
    if not stocks.empty:
        stocks = stocks.sort_values("score", ascending=False).reset_index(drop=True)
    return {"feed": feed.sort_values("age_hours"), "stocks": stocks, "sectors": sectors}
