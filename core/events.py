"""Detect market-moving events in headlines and which stocks/sectors they touch."""
from __future__ import annotations

import re

import config

# (event name, regex, direction, strength 0..1)
EVENT_RULES = [
    ("Earnings beat", r"beats? (estimates|expectations|street)|profit (rises|jumps|surges|soars|climbs|up \d)|"
                      r"record (profit|revenue|quarter)|strong (q[1-4]|quarter|results)|net profit .* (rise|jump)", 1, 0.8),
    ("Earnings miss", r"miss(es)? (estimates|expectations)|profit (falls|drops|declines|slumps|plunges|down \d)|"
                      r"weak (q[1-4]|quarter|results)|net loss|loss widens", -1, 0.8),
    ("Guidance up", r"raises? (guidance|outlook|forecast)|upbeat (guidance|outlook)", 1, 0.7),
    ("Guidance down", r"cuts? (guidance|outlook|forecast)|lowers? (guidance|outlook)|weak (guidance|outlook)", -1, 0.7),
    ("Broker upgrade", r"upgrade[sd]?|target (price )?(raised|hiked)|raises? target|initiates? .*buy|"
                       r"\bbuy rating|outperform|overweight", 1, 0.6),
    ("Broker downgrade", r"downgrade[sd]?|target (price )?(cut|lowered)|cuts? target|\bsell rating|"
                         r"underperform|underweight", -1, 0.6),
    ("Order win", r"(wins?|bags?|secures?|receives?|bagged|won) .*(order|contract|deal|project)|order (win|inflow)", 1, 0.6),
    ("Buyback / dividend", r"buyback|special dividend|bonus (issue|shares)|stock split|dividend", 1, 0.5),
    ("Promoter buying", r"promoters? (buys?|raises? stake|increases? stake)|stake (hike|increase)", 1, 0.5),
    ("Stake sale", r"block deal|stake sale|sells? stake|\bofs\b|offer for sale|promoters? (sells?|pledge)|"
                   r"offloads?", -1, 0.5),
    ("Fund raise / dilution", r"\bqip\b|rights issue|fund ?rais|preferential (issue|allotment)", -1, 0.3),
    ("Regulatory trouble", r"\bprobe\b|raid|sebi (notice|order|bars|ban)|\bed\b (raid|notice|probe)|penalty|"
                           r"fraud|show[- ]cause|income tax (raid|notice|demand)|tax demand|lawsuit|\bban(s|ned)?\b", -1, 0.8),
    ("Pharma approval", r"usfda (approval|nod|clears)|gets? (fda|dcgi) (approval|nod)|\beir\b", 1, 0.6),
    ("Pharma red flag", r"warning letter|import alert|form 483|observations? from (us)?fda", -1, 0.7),
    ("Management exit", r"\b(ceo|cfo|md|chairman|director)\b.*(resigns?|quits?|steps? down)|resignation", -1, 0.5),
    ("Deal / acquisition", r"acquir(e|es|ition)|merger|takeover|joint venture|\bjv\b|partnership", 1, 0.3),
    ("Rating action", r"(crisil|icra|care|moody|fitch|s&p).*(upgrade|positive)", 1, 0.4),
    ("Rating cut", r"(crisil|icra|care|moody|fitch|s&p).*(downgrade|negative)|credit watch", -1, 0.5),
]
_COMPILED = [(n, re.compile(p, re.I), d, s) for n, p, d, s in EVENT_RULES]

# Extra aliases people use in headlines -> NSE symbol
ALIASES = {
    "reliance": "RELIANCE", "ril": "RELIANCE", "hdfc bank": "HDFCBANK", "infosys": "INFY", "infy": "INFY",
    "tcs": "TCS", "tata consultancy": "TCS", "sbi": "SBIN", "state bank": "SBIN", "itc": "ITC",
    "icici bank": "ICICIBANK", "kotak": "KOTAKBANK", "l&t": "LT", "larsen": "LT", "axis bank": "AXISBANK",
    "airtel": "BHARTIARTL", "bharti": "BHARTIARTL", "hul": "HINDUNILVR", "hindustan unilever": "HINDUNILVR",
    "bajaj finance": "BAJFINANCE", "bajaj finserv": "BAJAJFINSV", "bajaj auto": "BAJAJ-AUTO",
    "maruti": "MARUTI", "tata motors": "TMPV", "tata steel": "TATASTEEL", "sun pharma": "SUNPHARMA",
    "wipro": "WIPRO", "hcl": "HCLTECH", "tech mahindra": "TECHM", "adani enterprises": "ADANIENT",
    "adani ports": "ADANIPORTS", "asian paints": "ASIANPAINT", "titan": "TITAN", "ultratech": "ULTRACEMCO",
    "ntpc": "NTPC", "ongc": "ONGC", "power grid": "POWERGRID", "coal india": "COALINDIA",
    "mahindra & mahindra": "M&M", "m&m": "M&M", "zomato": "ETERNAL", "eternal": "ETERNAL",
    "jio financial": "JIOFIN", "trent": "TRENT", "bharat electronics": "BEL", "bel": "BEL",
    "cipla": "CIPLA", "dr reddy": "DRREDDY", "dr. reddy": "DRREDDY", "eicher": "EICHERMOT",
    "grasim": "GRASIM", "hdfc life": "HDFCLIFE", "hero motocorp": "HEROMOTOCO", "hindalco": "HINDALCO",
    "indusind": "INDUSINDBK", "jsw steel": "JSWSTEEL", "nestle": "NESTLEIND", "sbi life": "SBILIFE",
    "shriram finance": "SHRIRAMFIN", "tata consumer": "TATACONSUM", "apollo hospitals": "APOLLOHOSP",
}
for sym, name in config.NEWS_NAMES.items():
    ALIASES.setdefault(name.lower(), sym)
_ALIAS_RE = [(re.compile(r"(?<![a-z])" + re.escape(a) + r"(?![a-z])", re.I), s)
             for a, s in sorted(ALIASES.items(), key=lambda x: -len(x[0]))]

SECTORS = {
    "Banks & finance": ["HDFCBANK", "ICICIBANK", "SBIN", "KOTAKBANK", "AXISBANK", "INDUSINDBK", "BAJFINANCE",
                        "BAJAJFINSV", "SHRIRAMFIN", "JIOFIN", "HDFCLIFE", "SBILIFE"],
    "IT": ["TCS", "INFY", "HCLTECH", "WIPRO", "TECHM"],
    "Auto": ["MARUTI", "TMPV", "M&M", "BAJAJ-AUTO", "EICHERMOT", "HEROMOTOCO"],
    "Oil & gas": ["RELIANCE", "ONGC"],
    "Metals": ["TATASTEEL", "JSWSTEEL", "HINDALCO", "COALINDIA"],
    "Pharma & health": ["SUNPHARMA", "CIPLA", "DRREDDY", "APOLLOHOSP"],
    "FMCG & consumer": ["HINDUNILVR", "ITC", "NESTLEIND", "TATACONSUM", "TITAN", "ASIANPAINT", "TRENT"],
    "Infra, power & capital goods": ["LT", "NTPC", "POWERGRID", "ADANIPORTS", "ADANIENT", "BEL", "ULTRACEMCO", "GRASIM"],
    "Realty": [],
}

# Macro headline -> sector effects
MACRO_RULES = [
    (r"rbi .*(cuts?|reduces?) (repo|rates?)|rate cut", {"Banks & finance": 1, "Auto": 1, "Realty": 1}, "RBI rate cut"),
    (r"rbi .*(hikes?|raises?) (repo|rates?)|rate hike", {"Banks & finance": -1, "Auto": -1, "Realty": -1}, "RBI rate hike"),
    (r"crude .*(surges?|jumps?|rises?|spikes?|soars?)|oil prices? (rise|jump|surge)",
     {"Oil & gas": 1, "FMCG & consumer": -1, "Auto": -1}, "Crude oil rising"),
    (r"crude .*(falls?|drops?|slumps?|plunges?|slides?)|oil prices? (fall|drop|slump)",
     {"Oil & gas": -1, "FMCG & consumer": 1, "Auto": 1}, "Crude oil falling"),
    (r"rupee .*\b(falls?|weakens?|slips?|record low|hits low)\b", {"IT": 1, "Pharma & health": 1}, "Rupee weakening"),
    (r"rupee .*\b(gains?|strengthens?|rises?)\b", {"IT": -1}, "Rupee strengthening"),
    (r"(us|trump).*(tariff|visa|h-1b)", {"IT": -1, "Pharma & health": -1}, "US tariff / visa news"),
    (r"fed .*(cuts?|dovish)", {"IT": 1, "Banks & finance": 1}, "Fed easing"),
    (r"fed .*(hikes?|hawkish)", {"IT": -1, "Banks & finance": -1}, "Fed tightening"),
    (r"(good|normal|above[- ]normal) monsoon", {"FMCG & consumer": 1, "Auto": 1}, "Good monsoon"),
    (r"(weak|deficient|below[- ]normal) monsoon", {"FMCG & consumer": -1, "Auto": -1}, "Weak monsoon"),
    (r"(auto|car|vehicle) sales .*(rise|jump|surge|grow|record)", {"Auto": 1}, "Strong auto sales"),
    (r"(auto|car|vehicle) sales .*(fall|drop|decline|slump)", {"Auto": -1}, "Weak auto sales"),
    (r"steel prices? .*(rise|hike)|china stimulus|metal prices? (rise|rally)", {"Metals": 1}, "Metal prices up"),
    (r"steel prices? .*(fall|cut)|metal prices? (fall|slump)", {"Metals": -1}, "Metal prices down"),
    (r"fii.*(sell|outflow)|foreign investors? (sell|pull)", {"Banks & finance": -1}, "FII selling"),
    (r"fii.*(buy|inflow)|foreign investors? (buy|pour)", {"Banks & finance": 1}, "FII buying"),
    (r"gst (cut|rate cut|reduc)", {"FMCG & consumer": 1, "Auto": 1}, "GST cut"),
]
_MACRO = [(re.compile(p, re.I), eff, name) for p, eff, name in MACRO_RULES]


def detect_events(text: str) -> list[tuple[str, int, float]]:
    out, seen = [], set()
    for name, rx, d, s in _COMPILED:
        if rx.search(text) and name not in seen:
            seen.add(name)
            out.append((name, d, s))
    # an upgrade-type event shouldn't also count as its opposite
    dirs = {d for _, d, _ in out}
    if len(dirs) > 1:
        out = [max(out, key=lambda x: x[2])]
    return out


def event_score(text: str) -> float:
    """Net event direction*strength in [-1, 1]; 0 if no known event."""
    ev = detect_events(text)
    if not ev:
        return 0.0
    return max(-1.0, min(1.0, sum(d * s for _, d, s in ev)))


def find_stocks(text: str) -> list[str]:
    found = []
    for rx, sym in _ALIAS_RE:
        if rx.search(text) and sym not in found:
            found.append(sym)
    return found


def macro_effects(text: str) -> list[tuple[str, dict]]:
    return [(name, eff) for rx, eff, name in _MACRO if rx.search(text)]
