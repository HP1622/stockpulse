"""NSE option chain analysis: PCR, max pain, OI support/resistance, strategy ideas.

NSE's website blocks some automated traffic; if fetching fails the app says so
and keeps working for everything else.
"""
from __future__ import annotations

import math
from datetime import datetime

import numpy as np
import pandas as pd

from core import data

# Lot sizes change from time to time - check nseindia.com before trading.
LOT_SIZES = {"NIFTY": 65, "BANKNIFTY": 30, "FINNIFTY": 60}
STRIKE_STEP = {"NIFTY": 50, "BANKNIFTY": 100, "FINNIFTY": 50}
INDEX_YAHOO = {"NIFTY": "^NSEI", "BANKNIFTY": "^NSEBANK", "FINNIFTY": "NIFTY_FIN_SERVICE.NS"}

_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                   "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/option-chain",
}


def _rows_to_df(rows: list[dict]) -> pd.DataFrame:
    out = []
    for r in rows:
        ce, pe = r.get("CE") or {}, r.get("PE") or {}
        out.append({
            "strike": r.get("strikePrice"),
            "expiry": r.get("expiryDate") or ce.get("expiryDate") or pe.get("expiryDate"),
            "ce_oi": ce.get("openInterest", 0) or 0, "ce_chg_oi": ce.get("changeinOpenInterest", 0) or 0,
            "ce_ltp": ce.get("lastPrice", np.nan), "ce_iv": ce.get("impliedVolatility", np.nan),
            "pe_oi": pe.get("openInterest", 0) or 0, "pe_chg_oi": pe.get("changeinOpenInterest", 0) or 0,
            "pe_ltp": pe.get("lastPrice", np.nan), "pe_iv": pe.get("impliedVolatility", np.nan),
        })
    return pd.DataFrame(out)


def _fetch_nse(symbol: str) -> tuple[pd.DataFrame, float, list[str]]:
    import requests
    s = requests.Session()
    s.headers.update(_HEADERS)
    s.get("https://www.nseindia.com/option-chain", timeout=10)  # sets cookies
    is_index = symbol in LOT_SIZES
    # Newer API (2025+): get expiries, then the chain for the nearest one
    try:
        info = s.get(f"https://www.nseindia.com/api/option-chain-contract-info?symbol={symbol}", timeout=10).json()
        expiries = info.get("expiryDates", [])
        if expiries:
            typ = "Indices" if is_index else "Equity"
            j = s.get(f"https://www.nseindia.com/api/option-chain-v3?type={typ}&symbol={symbol}&expiry={expiries[0]}",
                      timeout=10).json()
            rec = j.get("records", {})
            df = _rows_to_df(rec.get("data", []))
            if not df.empty:
                return df, float(rec.get("underlyingValue") or 0), expiries
    except Exception:
        pass
    # Older API
    path = "option-chain-indices" if is_index else "option-chain-equities"
    j = s.get(f"https://www.nseindia.com/api/{path}?symbol={symbol}", timeout=10).json()
    rec = j.get("records", {})
    expiries = rec.get("expiryDates", [])
    df = _rows_to_df(rec.get("data", []))
    if expiries:
        df = df[df["expiry"] == expiries[0]]
    return df, float(rec.get("underlyingValue") or 0), expiries


def _demo_chain(symbol: str) -> tuple[pd.DataFrame, float, list[str]]:
    px = data.get_prices(INDEX_YAHOO.get(symbol, symbol))
    spot = float(px["Close"].iloc[-1]) if not px.empty else 24000.0
    step = STRIKE_STEP.get(symbol, 50)
    atm = round(spot / step) * step
    rng = np.random.default_rng(7)
    rows = []
    for k in range(-20, 21):
        strike = atm + k * step
        dist = abs(k)
        ce_oi = int(rng.uniform(0.5, 1.5) * 1e5 * math.exp(-((k - 4) ** 2) / 40))
        pe_oi = int(rng.uniform(0.5, 1.5) * 1e5 * math.exp(-((k + 3) ** 2) / 40))
        iv = 13 + 0.08 * dist ** 1.5
        t = 5 / 365
        sd = spot * iv / 100 * math.sqrt(t)
        ce = max(spot - strike, 0) + sd * 0.4 * math.exp(-((strike - spot) / sd) ** 2 / 2)
        pe = max(strike - spot, 0) + sd * 0.4 * math.exp(-((strike - spot) / sd) ** 2 / 2)
        rows.append({"strikePrice": strike, "expiryDate": "DEMO",
                     "CE": {"openInterest": ce_oi, "changeinOpenInterest": int(ce_oi * rng.normal(0.05, 0.2)),
                            "lastPrice": round(ce, 1), "impliedVolatility": round(iv, 2)},
                     "PE": {"openInterest": pe_oi, "changeinOpenInterest": int(pe_oi * rng.normal(0.05, 0.2)),
                            "lastPrice": round(pe, 1), "impliedVolatility": round(iv, 2)}})
    return _rows_to_df(rows), spot, ["DEMO"]


def get_chain(symbol: str):
    if data.DEMO:
        return _demo_chain(symbol)
    return data._cached(f"oc:{symbol}", lambda: _fetch_nse(symbol), minutes=3)


def analyze_chain(df: pd.DataFrame, spot: float, symbol: str) -> dict:
    df = df.dropna(subset=["strike"]).sort_values("strike").reset_index(drop=True)
    total_ce, total_pe = df["ce_oi"].sum(), df["pe_oi"].sum()
    pcr = total_pe / total_ce if total_ce else np.nan

    # Max pain: strike where option buyers in total lose the most
    strikes = df["strike"].values
    pain = [((np.maximum(k - strikes, 0) * df["ce_oi"]).sum() +
             (np.maximum(strikes - k, 0) * df["pe_oi"]).sum()) for k in strikes]
    max_pain = float(strikes[int(np.argmin(pain))])

    above = df[df["strike"] >= spot]
    below = df[df["strike"] <= spot]
    resistance = float(above.loc[above["ce_oi"].idxmax(), "strike"]) if not above.empty else np.nan
    support = float(below.loc[below["pe_oi"].idxmax(), "strike"]) if not below.empty else np.nan

    atm_row = df.iloc[(df["strike"] - spot).abs().argmin()]
    atm_iv = np.nanmean([atm_row["ce_iv"], atm_row["pe_iv"]])
    straddle = (atm_row["ce_ltp"] or 0) + (atm_row["pe_ltp"] or 0)

    if pcr > 1.3:
        pcr_read = "High put writing - traders see support below (bullish lean), but >1.5 can mean overcrowded"
        pcr_dir = 1
    elif pcr < 0.7:
        pcr_read = "Heavy call writing - traders see a ceiling above (bearish lean)"
        pcr_dir = -1
    else:
        pcr_read = "Balanced - no strong directional positioning"
        pcr_dir = 0

    return {"symbol": symbol, "spot": spot, "pcr": pcr, "pcr_read": pcr_read, "pcr_dir": pcr_dir,
            "max_pain": max_pain, "support": support, "resistance": resistance,
            "atm_strike": float(atm_row["strike"]), "atm_iv": float(atm_iv) if not np.isnan(atm_iv) else None,
            "straddle": float(straddle), "chain": df}


def strategy_idea(view: str, vix: float | None, oc: dict) -> dict:
    """Map (direction view, volatility regime) to a defined-risk strategy with strikes."""
    sym = oc["symbol"]
    step = STRIKE_STEP.get(sym, 50)
    atm = oc["atm_strike"]
    lot = LOT_SIZES.get(sym, 1)
    chain = oc["chain"].set_index("strike")
    vol = "high" if (vix or 15) >= 17 else "low" if (vix or 15) <= 12.5 else "normal"

    def ltp(strike, side):
        try:
            v = chain.loc[strike, f"{side}_ltp"]
            return float(v) if pd.notna(v) else None
        except KeyError:
            return None

    def spread(buy_k, sell_k, side, credit=False):
        b, s = ltp(buy_k, side), ltp(sell_k, side)
        if b is None or s is None:
            return None
        width = abs(buy_k - sell_k)
        if credit:
            cr = s - b
            return {"net": f"credit ₹{cr:.1f}", "max_profit": cr * lot, "max_loss": (width - cr) * lot}
        db = b - s
        return {"net": f"debit ₹{db:.1f}", "max_profit": (width - db) * lot, "max_loss": db * lot}

    bull = "ullish" in view
    bear = "earish" in view
    if bull and vol != "high":
        legs = [f"BUY {sym} {atm:.0f} CE", f"SELL {sym} {atm + 2 * step:.0f} CE"]
        name, econ = "Bull call spread", spread(atm, atm + 2 * step, "ce")
        why = "Bullish view and options aren't expensive, so buying a spread is efficient."
    elif bull:
        legs = [f"SELL {sym} {atm - step:.0f} PE", f"BUY {sym} {atm - 3 * step:.0f} PE"]
        name, econ = "Bull put spread", spread(atm - 3 * step, atm - step, "pe", credit=True)
        why = "Bullish view with high volatility: collect rich premium instead of paying it."
    elif bear and vol != "high":
        legs = [f"BUY {sym} {atm:.0f} PE", f"SELL {sym} {atm - 2 * step:.0f} PE"]
        name, econ = "Bear put spread", spread(atm, atm - 2 * step, "pe")
        why = "Bearish view and options aren't expensive, so buying a spread is efficient."
    elif bear:
        legs = [f"SELL {sym} {atm + step:.0f} CE", f"BUY {sym} {atm + 3 * step:.0f} CE"]
        name, econ = "Bear call spread", spread(atm + 3 * step, atm + step, "ce", credit=True)
        why = "Bearish view with high volatility: collect rich premium instead of paying it."
    elif vol == "high":
        lo = oc["support"] if not np.isnan(oc["support"]) else atm - 4 * step
        hi = oc["resistance"] if not np.isnan(oc["resistance"]) else atm + 4 * step
        legs = [f"SELL {sym} {hi:.0f} CE", f"BUY {sym} {hi + 2 * step:.0f} CE",
                f"SELL {sym} {lo:.0f} PE", f"BUY {sym} {lo - 2 * step:.0f} PE"]
        name = "Iron condor (range-bound)"
        c1, c2 = spread(hi + 2 * step, hi, "ce", True), spread(lo - 2 * step, lo, "pe", True)
        econ = None
        if c1 and c2:
            cr = (c1["max_profit"] + c2["max_profit"])
            econ = {"net": f"credit ₹{cr / lot:.1f}", "max_profit": cr, "max_loss": 2 * step * lot - cr}
        why = "No clear direction and volatility is high: profit if the index stays between OI support and resistance."
    else:
        return {"name": "No trade / wait", "legs": [], "econ": None, "vol": vol,
                "why": "No clear direction and options are cheap - edge is low. Waiting is a valid position."}
    return {"name": name, "legs": legs, "econ": econ, "why": why, "vol": vol, "lot": lot}
