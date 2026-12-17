"""News, F&O, Mutual funds, Track record and Help pages."""
from __future__ import annotations

import sqlite3

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import config
import store
import ui
from core import data, signals, options as opt, mutual_funds as mf

PLOT_CFG = {"displayModeBar": False, "scrollZoom": False}


def _clean(fig, h=320):
    fig.update_layout(height=h, margin=dict(l=0, r=0, t=10, b=0), plot_bgcolor="#fff", paper_bgcolor="#fff",
                      dragmode=False)
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#f1f1f4", side="right")
    return fig


# ---------------------------------------------------------------------------
def page_news():
    st.markdown("<h1>News & sentiment</h1>", unsafe_allow_html=True)
    with st.spinner("Reading the latest market news..."):
        r = store.radar(tuple(ui.get_watchlist()))
    feed, stocks, sectors = r["feed"], r["stocks"], r["sectors"]
    if feed.empty:
        st.error("No headlines could be loaded right now.")
        return
    bull_n = int((feed["score"] >= 0.15).sum())
    bear_n = int((feed["score"] <= -0.15).sum())
    ui.tiles([("Headlines (72h)", len(feed)), ("Bullish", bull_n, "", ui.GREEN), ("Bearish", bear_n),
              ("Stocks in news", len(stocks))], 4)

    ui.section("Sector outlook from macro news")
    if sectors.empty:
        st.caption("No sector-moving macro news (RBI, crude, rupee, Fed, FII flows) right now.")
    else:
        fig = go.Figure(go.Bar(x=sectors["Score"], y=sectors["Sector"], orientation="h",
                               marker_color=[ui.GREEN if x > 0 else ui.RED for x in sectors["Score"]],
                               text=sectors["Drivers"], textposition="inside", insidetextanchor="middle",
                               hovertemplate="%{y}: %{x:+.2f}<br>%{text}<extra></extra>"))
        fig.update_xaxes(range=[-1, 1], tickvals=[-1, 0, 1], ticktext=["Headwind", "0", "Tailwind"])
        fig = _clean(fig, 50 + 38 * len(sectors))
        fig.update_yaxes(side="left", autorange="reversed")
        st.plotly_chart(fig, width="stretch", config=PLOT_CFG)

    if not stocks.empty:
        res = {x["r"]["symbol"]: x for x in store.scan(tuple(stocks["symbol"].head(40)), False)}
        a, b = st.columns(2)
        for col, title, sub in ((a, "🟢 Bullish from news", stocks[stocks["score"] >= config.SIGNAL_THRESHOLD]),
                                (b, "🔴 Bearish from news", stocks[stocks["score"] <= -config.SIGNAL_THRESHOLD]
                                 .sort_values("score"))):
            with col:
                ui.section(f"{title} · {len(sub)}")
                if sub.empty:
                    st.caption("None right now.")
                for _, row in sub.head(10).iterrows():
                    x = res.get(row["symbol"])
                    tech = x["r"]["tech_score"] if x else None
                    agree = ("✅ chart agrees" if tech is not None and np.sign(tech) == np.sign(row["score"]) and abs(tech) >= 0.1
                             else "➖ chart neutral" if tech is not None and abs(tech) < 0.1
                             else "⚠️ chart disagrees" if tech is not None else "")
                    with st.expander(f"**{row['symbol']}** · news {row['score']:+.2f} · {agree}"):
                        if row["events"]:
                            st.markdown(" ".join(ui.pill("WAIT", e) for e in row["events"]), unsafe_allow_html=True)
                        st.markdown("".join(ui.news_item(h["title"], h["link"], h["source"], h["age"], h["score"])
                                            for h in row["top"]), unsafe_allow_html=True)
                        st.markdown(f"<a href='{ui.stock_link(row['symbol'])}' target='_self' style='color:{ui.BLUE};"
                                    f"font-weight:600'>Open {row['symbol']} analysis →</a>", unsafe_allow_html=True)
        st.caption("Best setups are where news and chart agree. If they disagree, the news may already be priced in.")

    ui.section("All headlines")
    c1, c2 = st.columns([1.2, 2])
    tone = c1.segmented_control("Tone", ["All", "Bullish", "Bearish"], default="All", label_visibility="collapsed")
    q = c2.text_input("Search", placeholder="Search headlines (e.g. RBI, Infosys, results)", label_visibility="collapsed")
    f = feed
    if tone == "Bullish":
        f = f[f["score"] >= 0.15]
    elif tone == "Bearish":
        f = f[f["score"] <= -0.15]
    if q:
        f = f[f["title"].str.contains(q, case=False, regex=False)]
    st.markdown("".join(ui.news_item(h["title"], h["link"], h["source"], h["age_hours"], h["score"],
                                     " · ".join(h["events"] + h["stocks"])) for _, h in f.head(80).iterrows()),
                unsafe_allow_html=True)
    ui.disclaimer()


# ---------------------------------------------------------------------------
def _payoff(idea: dict, oc: dict):
    """Expiry payoff of the suggested legs."""
    chain = oc["chain"].set_index("strike")
    spot = oc["spot"]
    xs = np.linspace(spot * 0.94, spot * 1.06, 241)
    pnl = np.zeros_like(xs)
    for leg in idea["legs"]:
        side, _, k, typ = leg.split()
        k = float(k)
        prem = chain.loc[k, f"{typ.lower()}_ltp"] if k in chain.index else np.nan
        if pd.isna(prem):
            return None
        intrinsic = np.maximum(xs - k, 0) if typ == "CE" else np.maximum(k - xs, 0)
        pnl += (intrinsic - prem) * (1 if side == "BUY" else -1)
    pnl *= idea.get("lot", 1)
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=xs, y=np.where(pnl >= 0, pnl, np.nan), fill="tozeroy", mode="lines",
                             line=dict(color=ui.GREEN), fillcolor="rgba(0,179,134,.12)", name="Profit",
                             hovertemplate="At %{x:,.0f}: ₹%{y:,.0f}<extra></extra>"))
    fig.add_trace(go.Scatter(x=xs, y=np.where(pnl < 0, pnl, np.nan), fill="tozeroy", mode="lines",
                             line=dict(color=ui.RED), fillcolor="rgba(235,91,60,.12)", name="Loss",
                             hovertemplate="At %{x:,.0f}: ₹%{y:,.0f}<extra></extra>"))
    fig.add_vline(x=spot, line=dict(color=ui.BLUE, dash="dash"), annotation_text="Now")
    fig.update_layout(showlegend=False)
    return _clean(fig, 280)


def page_fno():
    st.markdown("<h1>F&O · Index options</h1>", unsafe_allow_html=True)
    st.markdown(f"<div style='background:#fff7e6;border-radius:12px;padding:10px 14px;font-size:13px;color:{ui.TEXT}'>"
                "⚠️ SEBI found about 9 in 10 individual F&O traders lose money. Use only defined-risk spreads, "
                "trade 1 lot, and never sell naked options.</div>", unsafe_allow_html=True)
    sym = st.segmented_control("Index", ["NIFTY", "BANKNIFTY", "FINNIFTY"], default="NIFTY") or "NIFTY"
    px, _, mood = store.market()
    try:
        with st.spinner("Fetching option chain from NSE..."):
            chain, spot, expiries = opt.get_chain(sym)
    except Exception:
        chain = None
    if chain is None or chain.empty:
        st.error("NSE didn't return the option chain. NSE often blocks cloud servers - this page works best "
                 "when you run the app on your own computer. Everything else in the app still works.")
        return
    oc = opt.analyze_chain(chain, spot, sym)
    vix_df = px.get("India VIX")
    vix = float(vix_df["Close"].iloc[-1]) if vix_df is not None and len(vix_df) else None
    idx_px = data.get_prices(opt.INDEX_YAHOO[sym])
    idx = signals.analyze(sym, idx_px, None, mood["score"]) if len(idx_px) else None
    view = signals.classify((idx["score"] if idx else 0) * 0.75 + oc["pcr_dir"] * 0.125)
    action = "BUY" if "ullish" in view else "SELL" if "earish" in view else "WAIT"

    ui.tiles([("Spot", f"{oc['spot']:,.0f}"), ("PCR", f"{oc['pcr']:.2f}"),
              ("India VIX", f"{vix:.1f}" if vix else "n/a"), ("Support (put OI)", f"{oc['support']:,.0f}"),
              ("Resistance (call OI)", f"{oc['resistance']:,.0f}"), ("Max pain", f"{oc['max_pain']:,.0f}")], 3)
    if oc["straddle"]:
        st.caption(f"Expiry {expiries[0] if expiries else ''}: options price in a move of about "
                   f"±{oc['straddle']:.0f} points ({oc['straddle'] / oc['spot'] * 100:.1f}%).")

    idea = opt.strategy_idea(view, vix, oc)
    st.markdown(f"<div class='sp-verdict {action}' style='margin-top:12px'><div style='font-size:12px;color:{ui.MUTED}'>"
                f"VIEW FOR {sym} · VOLATILITY {idea['vol'].upper()}</div>"
                f"<div class='act' style='color:{ui.color_for(1 if action == 'BUY' else -1 if action == 'SELL' else 0)}'>"
                f"{view}</div><div class='hl'><b>Idea: {ui.esc(idea['name'])}</b> - {ui.esc(idea['why'])}</div></div>",
                unsafe_allow_html=True)
    if idea["legs"]:
        st.markdown("".join(f"<div class='sp-reason'>{ui.pill('BUY' if l.startswith('BUY') else 'SELL', l.split()[0])}"
                            f" &nbsp;<b>{ui.esc(' '.join(l.split()[1:]))}</b></div>" for l in idea["legs"]),
                    unsafe_allow_html=True)
        if idea.get("econ"):
            e = idea["econ"]
            ui.tiles([("Net premium", e["net"]), ("Max profit / lot", f"₹{e['max_profit']:,.0f}"),
                      ("Max loss / lot", f"₹{e['max_loss']:,.0f}")], 3)
        fig = _payoff(idea, oc)
        if fig:
            st.caption("Profit or loss at expiry for 1 lot")
            st.plotly_chart(fig, width="stretch", config=PLOT_CFG)
        st.caption(f"Prices are last traded and will differ when you trade. Lot sizes used: {opt.LOT_SIZES} - "
                   "confirm on nseindia.com.")
    if idx:
        with st.expander("Why this view"):
            st.markdown(ui.reasons_html(idx["reasons"] + [(oc["pcr_read"], oc["pcr_dir"])]), unsafe_allow_html=True)

    ui.section("Open interest by strike")
    ch = oc["chain"]
    ch = ch[(ch["strike"] > oc["spot"] * 0.96) & (ch["strike"] < oc["spot"] * 1.04)]
    fig = go.Figure()
    fig.add_bar(x=ch["strike"], y=ch["ce_oi"], name="Calls (resistance)", marker_color=ui.RED)
    fig.add_bar(x=ch["strike"], y=ch["pe_oi"], name="Puts (support)", marker_color=ui.GREEN)
    fig.add_vline(x=oc["spot"], line=dict(color=ui.BLUE, dash="dash"))
    fig.update_layout(barmode="group", legend=dict(orientation="h", y=1.1))
    st.plotly_chart(_clean(fig, 320), width="stretch", config=PLOT_CFG)
    ui.disclaimer()


# ---------------------------------------------------------------------------
POPULAR_FUNDS = ["Parag Parikh Flexi Cap", "HDFC Mid Cap", "Nippon India Small Cap", "SBI Bluechip",
                 "ICICI Prudential Nifty 50 Index", "Quant Small Cap", "Mirae Asset Large & Midcap",
                 "Kotak Emerging Equity", "HDFC Balanced Advantage", "Axis ELSS Tax Saver"]


def page_funds():
    st.markdown("<h1>Mutual funds</h1>", unsafe_allow_html=True)
    px, _, _ = store.market()
    nifty = px.get("Nifty 50")
    climate = mf.investing_climate(nifty)
    act = {"Opportunity": "BUY", "Reasonable": "WAIT", "Near highs": "WAIT"}.get(climate["label"], "WAIT")
    st.markdown(f"<div class='sp-verdict {act}'><div style='font-size:12px;color:{ui.MUTED}'>INVESTING CLIMATE</div>"
                f"<div class='act' style='font-size:20px'>{ui.esc(climate['label'])}</div>"
                f"<div class='hl'>{ui.esc(climate['advice'])}</div></div>", unsafe_allow_html=True)
    st.write("")
    c1, c2 = st.columns([1, 1.4])
    pop = c1.selectbox("Popular funds", ["Search below..."] + POPULAR_FUNDS)
    q = c2.text_input("Search any fund", value="" if pop == "Search below..." else pop,
                      placeholder="e.g. axis small cap direct")
    if not q:
        st.caption("Pick a popular fund or type a fund name.")
        return
    results = [x for x in mf.search(q) if "direct" in x["schemeName"].lower() and "growth" in x["schemeName"].lower()] \
        or mf.search(q)
    if not results:
        st.warning("No funds found (or the fund data service is unreachable).")
        return
    names = {x["schemeName"]: x["schemeCode"] for x in results[:40]}
    pick = st.selectbox("Scheme", list(names), label_visibility="collapsed")
    try:
        with st.spinner("Loading NAV history..."):
            name, nav = mf.get_nav(names[pick])
    except Exception:
        st.error("Couldn't load this fund's NAV history right now.")
        return
    bench = data.get_prices("^NSEI", "max")
    a = mf.analyze(nav, bench["Close"] if len(bench) else None)

    st.markdown(f"<div style='font-size:18px;font-weight:600;color:{ui.TEXT};margin-top:8px'>{ui.esc(name)}</div>"
                f"<div style='color:{ui.MUTED};font-size:13px'>NAV ₹{nav.iloc[-1]:,.2f} on {nav.index[-1]:%d %b %Y}</div>",
                unsafe_allow_html=True)
    rets = a["returns"]
    t = []
    for p in ["6M", "1Y", "3Y", "5Y"]:
        val = rets.get(p)
        b = (a["bench_returns"] or {}).get(p)
        d = val - b if val is not None and b is not None else None
        t.append((f"{p} return{' / yr' if p in ('3Y', '5Y') else ''}", f"{val:.1f}%" if val is not None else "-",
                  f"{d:+.1f}% vs Nifty" if d is not None else "", ui.color_for(d or 0)))
    ui.tiles(t, 4)

    tf = st.segmented_control("Range", ["1Y", "3Y", "5Y", "All"], default="3Y", label_visibility="collapsed") or "3Y"
    n = nav if tf == "All" else nav[nav.index >= nav.index[-1] - pd.Timedelta(days=int(tf[0]) * 365)]
    up = n.iloc[-1] >= n.iloc[0]
    fig = go.Figure(go.Scatter(x=n.index, y=n.values, mode="lines", line=dict(color=ui.GREEN if up else ui.RED, width=2),
                               fill="tozeroy", fillcolor="rgba(0,179,134,0.08)" if up else "rgba(235,91,60,0.08)",
                               hovertemplate="%{x|%d %b %Y}<br>₹%{y:,.2f}<extra></extra>"))
    fig.update_yaxes(range=[n.min() * 0.95, n.max() * 1.03])
    st.plotly_chart(_clean(fig, 280), width="stretch", config=PLOT_CFG)

    ui.tiles([("Risk (volatility)", f"{a['volatility']:.1f}%" if a["volatility"] else "-"),
              ("Sharpe ratio", f"{a['sharpe']:.2f}" if a["sharpe"] is not None else "-"),
              ("Worst fall", f"{a['max_drawdown']:.0f}%"), ("Below its peak", f"{a['current_drawdown']:.1f}%")], 4)
    ui.section("Assessment")
    flags = list(a["flags"])
    if a["current_drawdown"] < -10:
        flags.append(("Fund is more than 10% below its peak - SIP instalments now buy units cheaper", 1))
    st.markdown(ui.reasons_html(flags), unsafe_allow_html=True)

    ui.section("SIP calculator")
    c = st.columns(3)
    amt = c[0].number_input("Monthly SIP (₹)", 500, 1_000_000, 5000, 500)
    yrs = c[1].slider("Years", 1, 30, 10)
    hist = rets.get("5Y") or rets.get("3Y") or 12.0
    rate = c[2].slider("Expected return % a year", 4.0, 20.0, float(round(min(max(hist * 0.8, 8), 16), 1)), 0.5,
                       help="Defaults to 80% of the fund's past return, capped between 8% and 16%.")
    months = yrs * 12
    i = rate / 100 / 12
    vals, invested = [], []
    total = 0.0
    for m in range(1, months + 1):
        total = (total + amt) * (1 + i)
        vals.append(total)
        invested.append(amt * m)
    ui.tiles([("You invest", f"₹{invested[-1]:,.0f}"), ("Estimated value", f"₹{vals[-1]:,.0f}"),
              ("Estimated gain", f"₹{vals[-1] - invested[-1]:,.0f}", "", ui.GREEN)], 3)
    x = list(range(1, months + 1))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=invested, name="Invested", line=dict(color="#c4c4cc")))
    fig.add_trace(go.Scatter(x=x, y=vals, name="Value", line=dict(color=ui.GREEN), fill="tonexty",
                             fillcolor="rgba(0,179,134,0.10)"))
    fig.update_xaxes(tickvals=[12 * y for y in range(1, yrs + 1, max(1, yrs // 6))],
                     ticktext=[f"{y}y" for y in range(1, yrs + 1, max(1, yrs // 6))])
    fig.update_layout(legend=dict(orientation="h", y=1.1), hovermode="x unified")
    st.plotly_chart(_clean(fig, 260), width="stretch", config=PLOT_CFG)
    st.caption("Estimates assume a steady return. Real returns vary year to year.")
    ui.disclaimer()


# ---------------------------------------------------------------------------
def page_track():
    st.markdown("<h1>Track record</h1>", unsafe_allow_html=True)
    st.caption("Every verdict the app shows is saved, then checked against the next trading day's close.")
    try:
        con = sqlite3.connect(config.DB_PATH)
        syms = list(pd.read_sql("SELECT DISTINCT symbol FROM signals", con)["symbol"])
        con.close()
    except Exception:
        syms = []
    prices = data.get_many_prices(sorted(syms)) if syms else {}
    log = signals.grade_signals(prices)
    if log.empty:
        st.info("Nothing logged yet. Open Home today and come back after the next session.")
        return
    graded = log[log["outcome"].isin(["hit", "miss"])]
    ui.tiles([("Signals saved", len(log)), ("Checked", len(graded)),
              ("Right direction", f"{(graded['outcome'] == 'hit').mean() * 100:.0f}%" if len(graded) else "-")], 3)
    if len(graded):
        g = graded.assign(hit=graded["outcome"] == "hit").groupby("as_of")["hit"].mean().sort_index() * 100
        fig = go.Figure(go.Bar(x=g.index, y=g.values, marker_color=[ui.GREEN if v >= 50 else ui.RED for v in g.values]))
        fig.add_hline(y=50, line=dict(dash="dot", color=ui.GREY))
        st.plotly_chart(_clean(fig, 240), width="stretch", config=PLOT_CFG)
    st.dataframe(log, hide_index=True, width="stretch")
    st.caption("The free cloud host can reset this history when the app restarts.")


def page_help():
    st.markdown("<h1>How it works</h1>", unsafe_allow_html=True)
    st.markdown(f"""
**The verdict** (BUY / SELL-AVOID / WAIT) is for the **next 1-5 trading sessions**, and combines:

- **Price chart ({config.WEIGHT_TECHNICAL:.0%})**: trend vs 20/50/200-day averages, MACD momentum, RSI, Bollinger
  stretch and volume.
- **News ({config.WEIGHT_NEWS:.0%})**: headlines from the last {config.NEWS_LOOKBACK_HOURS} hours. Events like results,
  upgrades, order wins, probes and block deals are detected and weighted. Newer news counts more.
- **Market mood**: Nifty trend, India VIX, US markets and crude oil.

A stock gets **BUY** only when the combined score is clearly positive, confidence isn't low, and the chart
signals haven't done worse than guessing on that stock in the past. Otherwise it's **WAIT**.

**Coverage**: every NSE-listed stock (about 2,000+) is scanned in the background: every 45 minutes during
market hours, every 6 hours otherwise. Buy ideas only include stocks trading at least ₹5 crore a day, and BUY/SELL is
given only to roughly the strongest 10% on each side (news-backed calls always qualify).

**Stop-loss and targets** come from the stock's average daily move (ATR): stop about 1.5× below, targets 2× and 3.5× above.

**Position size** keeps your loss at the stop to a fixed % of capital (1% is a common rule).

**Best time to check**: after 4 pm for the next day, and around 8:45 am for overnight news.

Data: Yahoo Finance (prices, may be ~15 min delayed), Google News + Indian business news RSS, NSE (options),
mfapi.in (mutual fund NAVs).
""")
    ui.disclaimer()
