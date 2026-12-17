"""Mutual fund analysis using the free mfapi.in NAV service (AMFI data)."""
from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd

from core import data
from core import technical as ta

RISK_FREE = 0.065  # approx. Indian T-bill yield, used for Sharpe ratio


def search(query: str) -> list[dict]:
    if data.DEMO:
        return [{"schemeCode": 100000 + i, "schemeName": f"{query.title()} Demo Fund {n} - Direct Growth"}
                for i, n in enumerate(["Flexi Cap", "Large Cap", "Mid Cap"])]
    import requests

    def fetch():
        try:
            r = requests.get("https://api.mfapi.in/mf/search", params={"q": query}, timeout=12)
            return r.json()
        except Exception:
            return []
    return data._cached(f"mfs:{query.lower()}", fetch, minutes=60)


def get_nav(code: int) -> tuple[str, pd.Series]:
    if data.DEMO:
        rng = np.random.default_rng(int(hashlib.md5(str(code).encode()).hexdigest()[:8], 16))
        idx = pd.bdate_range(end=pd.Timestamp.today().normalize(), periods=1500)
        nav = 50 * np.exp(np.cumsum(rng.normal(0.0005, 0.009, len(idx))))
        return f"Demo Fund {code}", pd.Series(nav, index=idx)
    import requests

    def fetch():
        j = requests.get(f"https://api.mfapi.in/mf/{code}", timeout=15).json()
        s = pd.Series({pd.to_datetime(x["date"], format="%d-%m-%Y"): float(x["nav"]) for x in j["data"]})
        return j.get("meta", {}).get("scheme_name", str(code)), s.sort_index()
    return data._cached(f"mfnav:{code}", fetch, minutes=240)


def _ret(s: pd.Series, days: int) -> float | None:
    start = s.index[-1] - pd.Timedelta(days=days)
    past = s[s.index <= start]
    if past.empty:
        return None
    r = s.iloc[-1] / past.iloc[-1]
    yrs = days / 365
    return (r ** (1 / yrs) - 1) * 100 if yrs >= 1 else (r - 1) * 100


def analyze(nav: pd.Series, bench: pd.Series | None = None) -> dict:
    nav = nav.dropna()
    daily = nav.pct_change().dropna()
    periods = {"1M": 30, "3M": 91, "6M": 182, "1Y": 365, "3Y": 1095, "5Y": 1825}
    rets = {k: _ret(nav, d) for k, d in periods.items()}
    bench_rets = {k: _ret(bench, d) for k, d in periods.items()} if bench is not None and len(bench) else {}

    one_y = daily[daily.index >= daily.index[-1] - pd.Timedelta(days=365)]
    vol = float(one_y.std() * np.sqrt(252) * 100) if len(one_y) > 20 else None
    peak = nav.cummax()
    dd = (nav / peak - 1) * 100
    max_dd = float(dd.min())
    cur_dd = float(dd.iloc[-1])
    sharpe = None
    if vol and rets.get("1Y") is not None:
        sharpe = (rets["1Y"] - RISK_FREE * 100) / vol

    # Rolling 3-year returns: how consistent has the fund been?
    rolling = None
    if len(nav) > 800:
        w = nav.resample("W").last().dropna()
        r3 = (w / w.shift(156)) ** (1 / 3) - 1
        r3 = r3.dropna() * 100
        if len(r3):
            rolling = {"min": float(r3.min()), "median": float(r3.median()), "max": float(r3.max()),
                       "pct_above_10": float((r3 > 10).mean() * 100)}

    flags = []
    if bench_rets.get("3Y") is not None and rets.get("3Y") is not None:
        diff = rets["3Y"] - bench_rets["3Y"]
        flags.append((f"3-year return {'beat' if diff >= 0 else 'lagged'} Nifty 50 by {abs(diff):.1f}% a year",
                      1 if diff >= 0 else -1))
    if max_dd < -35:
        flags.append((f"Deep worst-case fall ({max_dd:.0f}%) - needs a long holding period", -1))
    if sharpe is not None:
        flags.append((f"Sharpe ratio {sharpe:.2f} " + ("(good reward for risk)" if sharpe > 1 else
                      "(average)" if sharpe > 0.5 else "(weak reward for risk)"),
                      1 if sharpe > 1 else 0 if sharpe > 0.5 else -1))
    if rolling:
        flags.append((f"Gave >10% a year in {rolling['pct_above_10']:.0f}% of all 3-year windows", 0))

    return {"returns": rets, "bench_returns": bench_rets, "volatility": vol, "max_drawdown": max_dd,
            "current_drawdown": cur_dd, "sharpe": sharpe, "rolling3y": rolling, "flags": flags,
            "drawdown_series": dd}


def investing_climate(nifty: pd.DataFrame) -> dict:
    """SIP / lump-sum guidance from where the market stands (not a prediction)."""
    if nifty is None or len(nifty) < 200:
        return {"label": "Unknown", "advice": "Market data unavailable."}
    d = ta.add_indicators(nifty)
    c = d["Close"].iloc[-1]
    hi52 = d["Close"].iloc[-252:].max()
    off_high = (c / hi52 - 1) * 100
    above200 = c > d["SMA200"].iloc[-1]
    if off_high <= -15:
        label, advice = "Opportunity", (f"Nifty is {abs(off_high):.0f}% below its 52-week high. Historically a good "
                                         "time to add lump sums in 3-4 tranches over the next few weeks, alongside SIPs.")
    elif off_high <= -7:
        label, advice = "Reasonable", (f"Nifty is {abs(off_high):.0f}% off its high. Continue SIPs; moderate lump "
                                        "sums can be staggered over 2-3 months.")
    else:
        label, advice = "Near highs", (f"Nifty is within {abs(off_high):.0f}% of its 52-week high"
                                        f"{' and above its 200-day average' if above200 else ''}. Keep SIPs running; "
                                        "spread any large lump sum over 6-12 months (STP) rather than investing at once.")
    return {"label": label, "advice": advice, "off_high": off_high}
