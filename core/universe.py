"""The full list of NSE-listed stocks (downloaded from NSE, cached on disk)."""
from __future__ import annotations

import io
import os
import re
import time

import pandas as pd

import config
from core import data

CACHE_FILE = "nse_universe.csv"
EQUITY_URLS = [
    "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv",
    "https://archives.nseindia.com/content/equities/EQUITY_L.csv",
]
N500_URLS = [
    "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv",
    "https://archives.nseindia.com/content/indices/ind_nifty500list.csv",
]
_HDR = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
                      "Chrome/131.0 Safari/537.36", "Accept": "text/csv,*/*"}

_state: dict = {"df": None, "source": None}


def _get_csv(urls: list[str]) -> pd.DataFrame | None:
    import requests
    for u in urls:
        try:
            r = requests.get(u, headers=_HDR, timeout=20)
            if r.ok and len(r.content) > 1000:
                df = pd.read_csv(io.BytesIO(r.content))
                df.columns = [c.strip().upper() for c in df.columns]
                return df
        except Exception:
            continue
    return None


def _demo_universe() -> pd.DataFrame:
    rows = [{"symbol": s, "name": config.NEWS_NAMES.get(s, s), "industry": None} for s in config.NIFTY50]
    words = ["Aarav", "Bharat", "Coastal", "Deccan", "Everest", "Fortune", "Ganga", "Himalaya", "Indus", "Jupiter",
             "Kaveri", "Lotus", "Meghna", "Narmada", "Orient", "Pioneer", "Quantum", "Royal", "Sapphire", "Tirupati"]
    kinds = ["Industries", "Chemicals", "Textiles", "Pharma", "Finance", "Infra", "Steel", "Foods", "Power", "Tech"]
    ind = ["Chemicals", "Textiles", "Healthcare", "Financial Services", "Construction", "Metals & Mining",
           "Fast Moving Consumer Goods", "Power", "Information Technology", "Capital Goods"]
    for i in range(2050):
        k = i % 10
        rows.append({"symbol": f"DEMO{i:04d}", "name": f"{words[i % 20]} {kinds[k]} {i}",
                     "industry": ind[k] if i < 450 else None})
    return pd.DataFrame(rows)


def load(force: bool = False) -> pd.DataFrame:
    """Columns: symbol, name, industry (Nifty 500 stocks only), nifty500 (bool)."""
    if _state["df"] is not None and not force:
        return _state["df"]
    if data.DEMO:
        df = _demo_universe()
        df["nifty500"] = df["industry"].notna()
        _state.update(df=df, source="demo")
        _register_names(df)
        return df

    fresh = os.path.exists(CACHE_FILE) and time.time() - os.path.getmtime(CACHE_FILE) < 3 * 86400
    df = None
    if fresh and not force:
        try:
            df = pd.read_csv(CACHE_FILE)
            _state["source"] = "cache"
        except Exception:
            df = None
    if df is None:
        eq = _get_csv(EQUITY_URLS)
        if eq is not None and "SYMBOL" in eq.columns:
            ser = eq.get("SERIES", pd.Series(["EQ"] * len(eq))).astype(str).str.strip()
            eq = eq[ser.isin(["EQ", "BE", "BZ"])]
            df = pd.DataFrame({"symbol": eq["SYMBOL"].astype(str).str.strip(),
                               "name": eq.get("NAME OF COMPANY", eq["SYMBOL"]).astype(str).str.strip()})
            n5 = _get_csv(N500_URLS)
            if n5 is not None and "SYMBOL" in n5.columns:
                ind = dict(zip(n5["SYMBOL"].astype(str).str.strip(), n5.get("INDUSTRY", "").astype(str).str.strip()))
                df["industry"] = df["symbol"].map(ind)
            else:
                df["industry"] = None
            df = df.drop_duplicates("symbol")
            try:
                df.to_csv(CACHE_FILE, index=False)
            except Exception:
                pass
            _state["source"] = "nse"
        elif os.path.exists(CACHE_FILE):
            df = pd.read_csv(CACHE_FILE)
            _state["source"] = "stale cache"
    if df is None or df.empty:
        df = pd.DataFrame({"symbol": config.NIFTY50, "name": [config.name_of(s) for s in config.NIFTY50],
                           "industry": None})
        _state["source"] = "fallback"
    df["nifty500"] = df["industry"].notna()
    _state["df"] = df
    _register_names(df)
    return df


def source() -> str | None:
    return _state["source"]


_SUFFIX = re.compile(r"\b(limited|ltd\.?|ltd|private|pvt|the|\(india\)|india|corporation|corpn|company|co\.?|"
                     r"industries|enterprises|& co)\b\.?", re.I)


def short_name(name: str) -> str:
    """'Indian Railway Catering And Tourism Corporation Limited' -> 'Indian Railway Catering And Tourism'."""
    n = re.sub(r"\s+", " ", _SUFFIX.sub(" ", name)).strip(" .,-&")
    return n or name


def display_name(name: str) -> str:
    n = re.sub(r"\s+(limited|ltd\.?)\s*$", "", str(name).strip(), flags=re.I)
    return n.title() if n.isupper() else n


def _register_names(df: pd.DataFrame):
    for s, n in zip(df["symbol"], df["name"]):
        if s not in config.NEWS_NAMES:
            config.EXTRA_NAMES[s] = display_name(n)
