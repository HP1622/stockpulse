"""Shared look & feel: CSS, cards, pills, small HTML widgets."""
from __future__ import annotations

import html
import json
import os
from urllib.parse import quote

import streamlit as st

import config

GREEN, RED, GREY, BLUE = "#00b386", "#eb5b3c", "#7c7e8c", "#5367ff"
TEXT, MUTED, BORDER, SOFT = "#44475b", "#7c7e8c", "#e9e9eb", "#f7f7f9"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stMarkdown, .stText, button, input, textarea, select {{
  font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif !important;
}}
.block-container {{ padding-top: 3.2rem; padding-bottom: 4rem; max-width: 1180px; }}
h1, h2, h3 {{ color: {TEXT}; font-weight: 600 !important; letter-spacing: -0.01em; }}
h1 {{ font-size: 1.6rem !important; }} h2 {{ font-size: 1.25rem !important; }} h3 {{ font-size: 1.05rem !important; }}
#MainMenu, footer, [data-testid="stToolbarActions"], [data-testid="stAppDeployButton"] {{ display: none !important; }}
[data-testid="stMarkdownContainer"] a {{ text-decoration: none !important; }}
.sp-mood {{ position:relative; height:10px; border-radius:10px; margin:26px 4px 6px;
           background:linear-gradient(90deg,{RED},#f1f1f4 50%,{GREEN}); }}
.sp-mood .knob {{ position:absolute; top:-7px; width:24px; height:24px; border-radius:50%; background:#fff;
                 border:3px solid {TEXT}; transform:translateX(-50%); box-shadow:0 2px 6px rgba(0,0,0,.15); }}
.sp-mood-l {{ display:flex; justify-content:space-between; font-size:11px; color:{MUTED}; margin:0 2px; }}
.sp-tabbar {{ display:none; }}
@media (max-width:768px) {{
  .sp-tabbar {{ display:flex; position:fixed; left:0; right:0; bottom:0; z-index:999990; background:#fff;
               border-top:1px solid {BORDER}; padding:6px 4px calc(6px + env(safe-area-inset-bottom)); justify-content:space-around; }}
  .sp-tabbar a {{ flex:1; text-align:center; font-size:10.5px; color:{MUTED} !important; line-height:1.2; }}
  .sp-tabbar a .ic {{ font-size:20px; display:block; }}
  .sp-tabbar a.on {{ color:{GREEN} !important; font-weight:600; }}
  .block-container {{ padding-bottom:6rem; padding-left:1rem; padding-right:1rem; }}
}}
div[data-testid="stMetricValue"] {{ font-size: 1.3rem; }}
a, a:hover, .sp-card *, .sp-news * {{ text-decoration: none !important; }}

.sp-strip {{ display:flex; gap:10px; overflow-x:auto; padding:2px 0 10px; scrollbar-width:none; }}
.sp-strip::-webkit-scrollbar {{ display:none; }}
.sp-chip {{ flex:0 0 auto; border:1px solid {BORDER}; border-radius:12px; padding:8px 14px; background:#fff; min-width:128px; }}
.sp-chip .n {{ font-size:12px; color:{MUTED}; }}
.sp-chip .v {{ font-size:15px; font-weight:600; color:{TEXT}; }}
.sp-chip .c {{ font-size:12px; font-weight:500; }}

.sp-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(250px,1fr)); gap:12px; }}
.sp-card {{ display:block; border:1px solid {BORDER}; border-radius:14px; padding:14px 16px; background:#fff;
           color:{TEXT} !important; transition:box-shadow .15s, transform .15s; }}
.sp-card:hover {{ box-shadow:0 4px 18px rgba(0,0,0,.08); transform:translateY(-1px); }}
.sp-card .top {{ display:flex; justify-content:space-between; align-items:flex-start; gap:8px; }}
.sp-card .sym {{ font-weight:600; font-size:15px; }}
.sp-card .nm {{ font-size:12px; color:{MUTED}; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; max-width:150px; }}
.sp-card .px {{ font-size:18px; font-weight:600; margin-top:8px; }}
.sp-card .row {{ display:flex; justify-content:space-between; font-size:12px; color:{MUTED}; margin-top:8px; }}
.sp-card .row b {{ color:{TEXT}; font-weight:600; }}
.sp-card .why {{ font-size:12px; color:{MUTED}; margin-top:8px; line-height:1.35; }}

.sp-pill {{ display:inline-block; padding:3px 10px; border-radius:20px; font-size:12px; font-weight:600; letter-spacing:.02em; }}
.sp-BUY {{ background:#e6f7f3; color:{GREEN}; }} .sp-SELL {{ background:#fdeeea; color:{RED}; }}
.sp-WAIT {{ background:#f0f0f3; color:{GREY}; }}

.sp-bar {{ height:6px; border-radius:6px; background:{SOFT}; overflow:hidden; margin-top:6px; }}
.sp-bar > div {{ height:100%; border-radius:6px; }}

.sp-hero {{ border:1px solid {BORDER}; border-radius:16px; padding:18px 20px; background:#fff; }}
.sp-hero .big {{ font-size:28px; font-weight:700; color:{TEXT}; }}
.sp-verdict {{ border-radius:16px; padding:18px 20px; }}
.sp-verdict.BUY {{ background:linear-gradient(135deg,#e6f7f3,#f5fcfa); border:1px solid #bfe9dd; }}
.sp-verdict.SELL {{ background:linear-gradient(135deg,#fdeeea,#fef8f6); border:1px solid #f6cdc2; }}
.sp-verdict.WAIT {{ background:linear-gradient(135deg,#f0f0f3,#fafafb); border:1px solid {BORDER}; }}
.sp-verdict .act {{ font-size:26px; font-weight:700; }}
.sp-verdict .hl {{ font-size:14px; color:{TEXT}; margin-top:2px; }}
.sp-kv {{ display:grid; grid-template-columns:repeat(4,1fr); gap:10px; margin-top:14px; }}
.sp-kv div {{ background:#fff; border-radius:10px; padding:8px 10px; border:1px solid {BORDER}; }}
.sp-kv span {{ display:block; font-size:11px; color:{MUTED}; }}
.sp-kv b {{ font-size:15px; color:{TEXT}; }}
.sp-kv small {{ display:block; font-size:11px; margin-top:2px; }}
@media (max-width:640px) {{ .sp-kv {{ grid-template-columns:repeat(2,1fr) !important; }} .sp-hero .big {{ font-size:24px; }} }}

.sp-ladder {{ position:relative; height:54px; margin:18px 6px 6px; }}
.sp-ladder .line {{ position:absolute; top:22px; left:0; right:0; height:6px; border-radius:6px;
                   background:linear-gradient(90deg,{RED}33,{SOFT} 40%,{GREEN}33); }}
.sp-ladder .mk {{ position:absolute; top:0; transform:translateX(-50%); text-align:center; font-size:11px; color:{MUTED}; white-space:nowrap; }}
.sp-ladder .mk i {{ display:block; width:12px; height:12px; border-radius:50%; margin:15px auto 4px; border:2px solid #fff; box-shadow:0 0 0 1px {BORDER}; }}

.sp-news {{ display:block; border-bottom:1px solid {BORDER}; padding:10px 2px; color:{TEXT} !important; }}
.sp-news .t {{ font-size:14px; font-weight:500; line-height:1.35; }}
.sp-news .m {{ font-size:12px; color:{MUTED}; margin-top:3px; }}
.sp-dot {{ display:inline-block; width:8px; height:8px; border-radius:50%; margin-right:6px; vertical-align:middle; }}
.sp-reason {{ font-size:14px; padding:5px 0; color:{TEXT}; }}
.sp-section {{ font-size:13px; font-weight:600; color:{MUTED}; text-transform:uppercase; letter-spacing:.06em; margin:18px 0 8px; }}
.sp-disclaimer {{ font-size:11px; color:{MUTED}; margin-top:28px; border-top:1px solid {BORDER}; padding-top:10px; }}
div[data-testid="stExpander"] details {{ border-radius:12px; border-color:{BORDER}; }}
button[kind="secondary"] {{ border-radius:10px; }}
</style>
"""


def inject_css():
    st.markdown(CSS, unsafe_allow_html=True)


TABS = [("", "🏠", "Home"), ("explore", "🔥", "Explore"), ("stock", "📈", "Stock"),
        ("news", "📰", "News"), ("fno", "🎯", "F&O"), ("funds", "🏦", "Funds")]


def tabbar(active: str):
    """Fixed bottom navigation shown on phones (top menu is hidden there)."""
    links = "".join(f"<a href='./{p}' target='_self' class='{'on' if p == active else ''}'>"
                    f"<span class='ic'>{ic}</span>{lbl}</a>" for p, ic, lbl in TABS)
    st.markdown(f"<div class='sp-tabbar'>{links}</div>", unsafe_allow_html=True)


def mood_bar(score: float) -> str:
    pos = (max(-1, min(1, score)) + 1) / 2 * 100
    return (f"<div class='sp-mood'><div class='knob' style='left:{pos:.0f}%'></div></div>"
            f"<div class='sp-mood-l'><span>Bearish</span><span>Neutral</span><span>Bullish</span></div>")


def esc(x) -> str:
    return html.escape(str(x))


def color_for(x: float) -> str:
    return GREEN if x > 0 else RED if x < 0 else GREY


def fmt_px(x: float) -> str:
    return f"₹{x:,.2f}" if x < 100000 else f"{x:,.0f}"


def chg(x: float) -> str:
    return f"<span style='color:{color_for(x)}'>{'+' if x > 0 else ''}{x:.2f}%</span>"


def heat(x: float, rng: float) -> str:
    """Red - light grey - green colour for a value in [-rng, rng]."""
    t = max(-1.0, min(1.0, x / rng)) if rng else 0.0
    base, tgt = (241, 241, 244), ((0, 179, 134) if t > 0 else (235, 91, 60))
    a = abs(t) ** 0.8
    return "#%02x%02x%02x" % tuple(round(b + (c - b) * a) for b, c in zip(base, tgt))


def pill(action: str, label: str | None = None) -> str:
    return f"<span class='sp-pill sp-{action}'>{esc(label or action)}</span>"


def bar(frac: float, color: str) -> str:
    return f"<div class='sp-bar'><div style='width:{max(0, min(frac, 1)) * 100:.0f}%;background:{color}'></div></div>"


def strip(items: list[tuple[str, float, float]]):
    chips = "".join(
        f"<div class='sp-chip'><div class='n'>{esc(n)}</div><div class='v'>{v:,.2f}</div>"
        f"<div class='c'>{chg(c)}</div></div>" for n, v, c in items)
    st.markdown(f"<div class='sp-strip'>{chips}</div>", unsafe_allow_html=True)


PAGES: dict = {}


def open_stock(symbol: str):
    st.session_state["symbol"] = symbol
    st.query_params["s"] = symbol
    if "stock" in PAGES:
        st.switch_page(PAGES["stock"])


def stock_link(symbol: str) -> str:
    return f"./stock?s={quote(symbol)}"


def stock_card(r: dict, v: dict) -> str:
    sym = r["symbol"]
    reason = next((t for t, d in r["reasons"] if d == (1 if v["action"] == "BUY" else -1 if v["action"] == "SELL" else 0)),
                  r["reasons"][0][0] if r["reasons"] else "")
    act_label = {"BUY": "BUY", "SELL": "SELL / AVOID", "WAIT": "WAIT"}[v["action"]]
    col = GREEN if v["action"] == "BUY" else RED if v["action"] == "SELL" else GREY
    tgt = (f"<div class='row'><span>Stop <b>{fmt_px(v['stop'])}</b></span><span>Target <b>{fmt_px(v['t1'])}</b></span></div>"
           if v["action"] != "WAIT" else
           f"<div class='row'><span>RSI <b>{r['rsi']:.0f}</b></span><span>5D {chg(r['change5_pct'])}</span></div>")
    return (f"<a class='sp-card' href='{stock_link(sym)}' target='_self' style='text-decoration:none'>"
            f"<div class='top'><div><div class='sym'>{esc(sym)}</div><div class='nm'>{esc(config.name_of(sym))}</div></div>"
            f"{pill(v['action'], act_label)}</div>"
            f"<div class='px'>{fmt_px(r['close'])} <span style='font-size:13px'>{chg(r['change_pct'])}</span></div>"
            f"{tgt}"
            f"<div class='row'><span>Signal strength · {esc(r['confidence'])} confidence</span></div>{bar(v['strength'], col)}"
            f"<div class='why'>{esc(reason)}</div></a>")


def card_grid(cards: list[str]):
    st.markdown(f"<div class='sp-grid'>{''.join(cards)}</div>", unsafe_allow_html=True)


def news_item(title, link, source, age_h, score, tags: str = "") -> str:
    col = GREEN if score >= 0.15 else RED if score <= -0.15 else "#c4c4cc"
    mood = "Bullish" if score >= 0.15 else "Bearish" if score <= -0.15 else "Neutral"
    when = f"{age_h:.0f}h ago" if age_h >= 1 else "just now"
    inner = (f"<div class='t'><span class='sp-dot' style='background:{col}'></span>{esc(title)}</div>"
             f"<div class='m'>{esc(source)} · {when} · <span style='color:{col};font-weight:600'>{mood}</span>"
             f"{' · ' + esc(tags) if tags else ''}</div>")
    if link:
        return f"<a class='sp-news' href='{esc(link)}' target='_blank'>{inner}</a>"
    return f"<div class='sp-news'>{inner}</div>"


def section(title: str):
    st.markdown(f"<div class='sp-section'>{esc(title)}</div>", unsafe_allow_html=True)


def reasons_html(reasons: list[tuple[str, int]]) -> str:
    icon = {1: f"<span style='color:{GREEN}'>▲</span>", -1: f"<span style='color:{RED}'>▼</span>",
            0: f"<span style='color:{GREY}'>●</span>"}
    return "".join(f"<div class='sp-reason'>{icon[d]} &nbsp;{esc(t)}</div>" for t, d in reasons)


def ladder(v: dict) -> str:
    pts = [("Stop", v["stop"], RED), ("Entry", v["entry"], BLUE), ("Target 1", v["t1"], GREEN), ("Target 2", v["t2"], GREEN)]
    lo, hi = min(p[1] for p in pts), max(p[1] for p in pts)
    span = hi - lo or 1
    mks = "".join(f"<div class='mk' style='left:{4 + (p - lo) / span * 92:.1f}%'>{n}<i style='background:{c}'></i>"
                  f"<b style='color:{TEXT}'>{fmt_px(p)}</b></div>" for n, p, c in pts)
    return f"<div class='sp-ladder'><div class='line'></div>{mks}</div><div style='height:22px'></div>"


def tiles(items: list[tuple], cols: int = 3):
    """Compact metric tiles: (label, value[, sub, sub_color]). 2 per row on phones."""
    cells = []
    for it in items:
        lbl, val = it[0], it[1]
        sub = f"<small style='color:{it[3] if len(it) > 3 else MUTED}'>{esc(it[2])}</small>" \
            if len(it) > 2 and it[2] else ""
        cells.append(f"<div><span>{esc(lbl)}</span><b>{esc(val)}</b>{sub}</div>")
    st.markdown(f"<div class='sp-kv' style='grid-template-columns:repeat({cols},1fr);margin:8px 0'>"
                f"{''.join(cells)}</div>", unsafe_allow_html=True)


def disclaimer():
    st.markdown("<div class='sp-disclaimer'>For education only, not investment advice. Signals are probabilities "
                "based on news and price patterns, and are often wrong. Use a stop-loss and size positions so one "
                "loss can't hurt you.</div>", unsafe_allow_html=True)


# ---- Watchlist (saved on the server; one personal user) --------------------
_WL_FILE = "watchlist.json"


def get_watchlist() -> list[str]:
    if "watchlist" not in st.session_state:
        wl = None
        try:
            if os.path.exists(_WL_FILE):
                wl = json.load(open(_WL_FILE))
        except Exception:
            wl = None
        st.session_state["watchlist"] = wl or list(config.WATCHLIST)
    return st.session_state["watchlist"]


def save_watchlist(wl: list[str]):
    st.session_state["watchlist"] = wl
    try:
        json.dump(wl, open(_WL_FILE, "w"))
    except Exception:
        pass
