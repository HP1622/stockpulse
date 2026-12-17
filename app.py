"""StockPulse India - news + technical signals for stocks, options and mutual funds.

Run:  streamlit run app.py
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import config
from core import data, signals, options as opt, mutual_funds as mf, news_radar as nr

st.set_page_config(page_title="StockPulse India", page_icon="📈", layout="wide")

COLORS = {"Strong bullish": "#0a8a3a", "Bullish": "#38b26b", "Neutral": "#8a8f98",
          "Bearish": "#e06464", "Strong bearish": "#b3261e"}
ARROW = {1: "🟢", -1: "🔴", 0: "⚪"}


def badge(sig: str) -> str:
    return (f"<span style='background:{COLORS[sig]};color:white;padding:3px 10px;"
            f"border-radius:12px;font-weight:600'>{sig}</span>")


def inr(x: float) -> str:
    return f"₹{x:,.2f}"


# --------------------------------------------------------------------------
# Cached loaders
# --------------------------------------------------------------------------
@st.cache_data(ttl=config.CACHE_MINUTES * 60, show_spinner=False)
def load_market():
    px = {name: data.get_prices(t, "1y") for name, t in config.MARKET_TICKERS.items()}
    news = data.get_market_news()
    return px, news


@st.cache_data(ttl=config.CACHE_MINUTES * 60, show_spinner=False)
def load_radar(symbols: tuple[str, ...]):
    return nr.analyse(nr.collect(list(symbols)))


@st.cache_data(ttl=config.CACHE_MINUTES * 60, show_spinner=False)
def load_scan(symbols: tuple[str, ...], with_news: bool, market_bias: float):
    prices = data.get_many_prices(list(symbols))
    news = {}
    if with_news:
        with ThreadPoolExecutor(max_workers=8) as ex:
            for s, n in zip(symbols, ex.map(data.get_stock_news, symbols)):
                news[s] = n
    results = []
    for s in symbols:
        r = signals.analyze(s, prices.get(s), news.get(s), market_bias)
        if r:
            results.append(r)
    return results, prices


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
st.sidebar.title("📈 StockPulse India")
page = st.sidebar.radio("Go to", ["Market overview", "News radar", "Stock scanner", "Stock deep-dive",
                                  "Options (F&O)", "Mutual funds", "Track record", "How it works"])
if data.DEMO:
    st.sidebar.warning("DEMO MODE - simulated data. Unset STOCKPULSE_DEMO for live data.")
if st.sidebar.button("🔄 Refresh data"):
    st.cache_data.clear()
    data._cache.clear()
st.sidebar.caption("Signals are probabilities, not certainties. Educational use only - "
                   "not investment advice. Always use a stop-loss.")

with st.spinner("Loading market data and news..."):
    market_px, market_news = load_market()
mood = signals.market_mood(market_px, market_news)


# --------------------------------------------------------------------------
# Pages
# --------------------------------------------------------------------------
def page_market():
    st.header("Market overview")
    st.markdown(f"**Overall market mood for the next session:** {badge(mood['label'])} "
                f"&nbsp; score {mood['score']:+.2f}", unsafe_allow_html=True)
    cols = st.columns(4)
    for i, (name, df) in enumerate(market_px.items()):
        if df is None or len(df) < 2:
            cols[i % 4].metric(name, "n/a")
            continue
        last, prev = df["Close"].iloc[-1], df["Close"].iloc[-2]
        cols[i % 4].metric(name, f"{last:,.2f}", f"{(last / prev - 1) * 100:+.2f}%")

    c1, c2 = st.columns([1, 1])
    with c1:
        st.subheader("What's driving the mood")
        for name, s, w in mood["parts"]:
            st.write(f"{ARROW[int(np.sign(s)) if abs(s) > 0.1 else 0]} **{name}** "
                     f"({w * 100:.0f}% weight): {s:+.2f}")
        for n in mood["notes"]:
            st.caption(n)
    with c2:
        nifty = market_px.get("Nifty 50")
        if nifty is not None and len(nifty):
            fig = go.Figure(go.Scatter(x=nifty.index, y=nifty["Close"], line=dict(color="#2b6cb0")))
            fig.update_layout(title="Nifty 50 (1 year)", height=300, margin=dict(l=10, r=10, t=40, b=10))
            st.plotly_chart(fig, width="stretch")

    st.subheader("Latest market headlines")
    items = mood.get("news") or []
    if not items:
        st.info("No market headlines could be loaded.")
    for it in items[:25]:
        d = 1 if it["sentiment"] >= 0.15 else -1 if it["sentiment"] <= -0.15 else 0
        link = f"[{it['title']}]({it['link']})" if it["link"] else it["title"]
        st.markdown(f"{ARROW[d]} {link}  \n<small>{it['source']} · {it['age_hours']:.0f}h ago · "
                    f"tone {it['sentiment']:+.2f}</small>", unsafe_allow_html=True)


def page_radar():
    st.header("News radar - news-driven bullish & bearish calls")
    st.caption(f"Scans market feeds and targeted news searches from the last {config.NEWS_LOOKBACK_HOURS} hours, "
               "detects events (results, upgrades, orders, probes, block deals...), maps them to stocks and "
               "sectors, then checks each call against the price chart.")
    c1, c2 = st.columns(2)
    deep = c1.toggle("Also search news for every watchlist stock", value=True)
    confirm = c2.toggle("Confirm with price charts", value=True)
    with st.spinner("Reading the news..."):
        r = load_radar(tuple(config.WATCHLIST) if deep else tuple())
    feed, stocks, sectors = r["feed"], r["stocks"], r["sectors"]
    if feed.empty:
        st.error("No headlines could be loaded. Check your internet connection.")
        return

    m = st.columns(4)
    m[0].metric("Headlines read", len(feed))
    m[1].metric("Stocks mentioned", len(stocks))
    m[2].metric("With a market event", int(feed["events"].map(bool).sum()))
    m[3].markdown(f"**Market mood**<br>{badge(mood['label'])}", unsafe_allow_html=True)

    st.subheader("Sector outlook from macro news")
    if sectors.empty:
        st.info("No sector-moving macro headlines (RBI, crude, rupee, Fed, FII flows...) right now.")
    else:
        sc = {"Tailwind": "#38b26b", "Headwind": "#e06464", "Mixed": "#8a8f98"}
        st.dataframe(sectors[["Sector", "Outlook", "Score", "Drivers"]].style
                     .map(lambda v: f"color:{sc.get(v, 'inherit')};font-weight:600", subset=["Outlook"])
                     .format({"Score": "{:+.2f}"}), width="stretch", hide_index=True)

    if stocks.empty:
        st.info("No headlines mentioned specific Nifty 50 / watchlist companies.")
    else:
        tech = {}
        if confirm:
            cand = list(stocks.head(12)["symbol"]) + list(stocks.tail(12)["symbol"])
            with st.spinner("Checking price charts..."):
                px = data.get_many_prices(list(dict.fromkeys(cand)))
            for sym, df in px.items():
                a = signals.analyze(sym, df, None)
                if a:
                    tech[sym] = a["tech_score"]

        def card(row):
            t = tech.get(row["symbol"])
            final = row["score"] if t is None else 0.6 * row["score"] + 0.4 * t
            call = signals.classify(final)
            if t is None:
                chart = "chart not checked"
            elif np.sign(t) == np.sign(row["score"]) and abs(t) >= 0.1:
                chart = "✅ chart agrees"
            elif abs(t) < 0.1:
                chart = "➖ chart neutral"
            else:
                chart = "⚠️ chart disagrees"
            with st.expander(f"{row['symbol']} · {call} · news {row['score']:+.2f} · {chart}"):
                st.markdown(f"**Prediction (1-5 sessions):** {badge(call)} &nbsp; combined score {final:+.2f}",
                            unsafe_allow_html=True)
                if row["events"]:
                    st.write("**Events:** " + " · ".join(row["events"]))
                if row["sector"] != "-" and abs(row["sector_effect"]) > 0.02:
                    st.write(f"**Sector ({row['sector']}):** {'tailwind' if row['sector_effect'] > 0 else 'headwind'} "
                             f"from macro news ({row['sector_effect']:+.2f})")
                if t is not None:
                    st.write(f"**Technical score:** {t:+.2f}")
                for h in row["top"]:
                    d = 1 if h["score"] >= 0.15 else -1 if h["score"] <= -0.15 else 0
                    link = f"[{h['title']}]({h['link']})" if h["link"] else h["title"]
                    st.markdown(f"{ARROW[d]} {link}  \n<small>{h['source']} · {h['age']:.0f}h ago · "
                                f"tone {h['score']:+.2f}</small>", unsafe_allow_html=True)

        bull = stocks[stocks["score"] >= config.SIGNAL_THRESHOLD].head(12)
        bear = stocks[stocks["score"] <= -config.SIGNAL_THRESHOLD].sort_values("score").head(12)
        lc, rc = st.columns(2)
        with lc:
            st.subheader(f"🟢 Bullish from news ({len(bull)})")
            if bull.empty:
                st.caption("None above the threshold.")
            for _, row in bull.iterrows():
                card(row)
        with rc:
            st.subheader(f"🔴 Bearish from news ({len(bear)})")
            if bear.empty:
                st.caption("None below the threshold.")
            for _, row in bear.iterrows():
                card(row)
        st.caption("Best setups: news and chart agree. When they disagree the news may already be priced in.")

    st.subheader("All headlines")
    f1, f2, f3 = st.columns([1, 2, 2])
    tone = f1.selectbox("Tone", ["All", "Bullish", "Bearish"])
    all_ev = sorted({e for evs in feed["events"] for e in evs})
    pick = f2.multiselect("Event type", all_ev)
    q = f3.text_input("Search headlines")
    f = feed
    if tone == "Bullish":
        f = f[f["score"] >= 0.15]
    elif tone == "Bearish":
        f = f[f["score"] <= -0.15]
    if pick:
        f = f[f["events"].map(lambda e: any(x in e for x in pick))]
    if q:
        f = f[f["title"].str.contains(q, case=False, regex=False)]
    for _, h in f.head(60).iterrows():
        d = 1 if h["score"] >= 0.15 else -1 if h["score"] <= -0.15 else 0
        link = f"[{h['title']}]({h['link']})" if h["link"] else h["title"]
        tags = " · ".join(h["events"] + h["stocks"])
        st.markdown(f"{ARROW[d]} {link}  \n<small>{h['source']} · {h['age_hours']:.0f}h ago · tone "
                    f"{h['score']:+.2f}{' · ' + tags if tags else ''}</small>", unsafe_allow_html=True)
    if len(f) > 60:
        st.caption(f"Showing 60 of {len(f)}. Use the filters to narrow down.")


def page_scanner():
    st.header("Stock scanner - next-session outlook")
    c1, c2, c3 = st.columns([2, 1, 1])
    universe = c1.selectbox("Universe", ["My watchlist", "Nifty 50", "Watchlist + Nifty 50", "Custom"])
    with_news = c2.toggle("Include news (slower)", value=True)
    only = c3.selectbox("Show", ["All", "Bullish only", "Bearish only"])
    if universe == "Custom":
        txt = st.text_input("NSE symbols, comma separated", "RELIANCE, TCS, HDFCBANK")
        syms = [s.strip().upper() for s in txt.split(",") if s.strip()]
    elif universe == "My watchlist":
        syms = config.WATCHLIST
    elif universe == "Nifty 50":
        syms = config.NIFTY50
    else:
        syms = list(dict.fromkeys(config.WATCHLIST + config.NIFTY50))

    with st.spinner(f"Analysing {len(syms)} stocks..."):
        results, prices = load_scan(tuple(syms), with_news, mood["score"])
    if not results:
        st.error("No data returned. Check your internet connection or the symbols.")
        return
    signals.log_signals(results)
    missing = sorted(set(syms) - {r["symbol"] for r in results})
    if missing:
        st.caption(f"Skipped (no data): {', '.join(missing)}")

    rows = [{"Symbol": r["symbol"], "Signal": r["signal"], "Confidence": r["confidence"],
             "Score": round(r["score"], 2), "Close": round(r["close"], 2),
             "1D %": round(r["change_pct"], 2), "5D %": round(r["change5_pct"], 2),
             "RSI": round(r["rsi"]), "Tech": round(r["tech_score"], 2),
             "News": round(r["news_score"], 2), "Headlines": r["news_count"],
             "Stop (1.5 ATR)": round(r["close"] - np.sign(r["score"] or 1) * 1.5 * r["levels"]["atr"], 2)}
            for r in results]
    df = pd.DataFrame(rows).sort_values("Score", ascending=False)
    if only == "Bullish only":
        df = df[df["Signal"].str.contains("ullish")]
    elif only == "Bearish only":
        df = df[df["Signal"].str.contains("earish")]

    def color(v):
        return f"color:{COLORS.get(v, 'inherit')};font-weight:600"

    fmt = {c: "{:.2f}" for c in ["Score", "Close", "1D %", "5D %", "Tech", "News", "Stop (1.5 ATR)"]}
    st.dataframe(df.style.map(color, subset=["Signal"]).format(fmt)
                 .background_gradient(subset=["Score"], cmap="RdYlGn", vmin=-0.6, vmax=0.6),
                 width="stretch", hide_index=True, height=min(38 * len(df) + 40, 700))
    b = (df["Signal"].str.contains("ullish")).sum()
    br = (df["Signal"].str.contains("earish")).sum()
    st.caption(f"{b} bullish · {br} bearish · {len(df) - b - br} neutral. "
               "Open 'Stock deep-dive' for the reasons behind any signal.")
    st.session_state["scan"] = {r["symbol"]: r for r in results}


def candle_chart(d: pd.DataFrame, title: str, lv: dict | None = None):
    d = d.iloc[-180:]
    fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.6, 0.2, 0.2], vertical_spacing=0.03)
    fig.add_trace(go.Candlestick(x=d.index, open=d["Open"], high=d["High"], low=d["Low"], close=d["Close"],
                                 name="Price"), 1, 1)
    for col, c in (("SMA20", "#f6ad55"), ("SMA50", "#4299e1"), ("SMA200", "#805ad5")):
        fig.add_trace(go.Scatter(x=d.index, y=d[col], name=col, line=dict(width=1.2, color=c)), 1, 1)
    fig.add_trace(go.Scatter(x=d.index, y=d["BB_upper"], name="Bollinger", line=dict(width=0.6, color="#aaa", dash="dot")), 1, 1)
    fig.add_trace(go.Scatter(x=d.index, y=d["BB_lower"], showlegend=False, line=dict(width=0.6, color="#aaa", dash="dot")), 1, 1)
    if lv:
        for k, c in (("r1", "#e06464"), ("s1", "#38b26b")):
            fig.add_hline(y=lv[k], line=dict(color=c, dash="dash", width=1), row=1, col=1,
                          annotation_text=k.upper(), annotation_position="right")
    fig.add_trace(go.Bar(x=d.index, y=d["MACD_hist"], name="MACD hist",
                         marker_color=np.where(d["MACD_hist"] >= 0, "#38b26b", "#e06464")), 2, 1)
    fig.add_trace(go.Scatter(x=d.index, y=d["RSI"], name="RSI", line=dict(color="#2b6cb0")), 3, 1)
    fig.add_hline(y=70, line=dict(color="#e06464", dash="dot", width=1), row=3, col=1)
    fig.add_hline(y=30, line=dict(color="#38b26b", dash="dot", width=1), row=3, col=1)
    fig.update_layout(title=title, height=650, xaxis_rangeslider_visible=False,
                      margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=1.02))
    st.plotly_chart(fig, width="stretch")


def page_deepdive():
    st.header("Stock deep-dive")
    default = config.WATCHLIST[0] if config.WATCHLIST else "RELIANCE"
    sym = st.text_input("NSE symbol", default).strip().upper()
    if not sym:
        return
    with st.spinner(f"Analysing {sym}..."):
        px = data.get_prices(sym)
        news = data.get_stock_news(sym)
        r = signals.analyze(sym, px, news, mood["score"])
    if not r:
        st.error(f"No price data for {sym}. Check the NSE symbol (e.g. HDFCBANK, M&M).")
        return
    signals.log_signals([r])
    lv = r["levels"]

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Close", inr(r["close"]), f"{r['change_pct']:+.2f}%")
    c2.markdown(f"**Outlook (1-5 sessions)**<br>{badge(r['signal'])}<br>"
                f"<small>Confidence: {r['confidence']} · score {r['score']:+.2f}</small>", unsafe_allow_html=True)
    c3.metric("Technical score", f"{r['tech_score']:+.2f}")
    c4.metric("News score", f"{r['news_score']:+.2f}", f"{r['news_count']} headlines", delta_color="off")

    left, right = st.columns([1, 1])
    with left:
        st.subheader("Why")
        for text, d in r["reasons"]:
            st.write(f"{ARROW[d]} {text}")
    with right:
        st.subheader("Key levels for next session")
        bull = r["score"] >= 0
        stop = r["close"] - 1.5 * lv["atr"] if bull else r["close"] + 1.5 * lv["atr"]
        target = r["close"] + 2 * lv["atr"] if bull else r["close"] - 2 * lv["atr"]
        st.table(pd.DataFrame({
            "Level": ["Resistance 2", "Resistance 1", "Pivot", "Support 1", "Support 2",
                      "Typical daily move (ATR)", f"Suggested stop ({'long' if bull else 'short'})",
                      f"First target ({'long' if bull else 'short'})"],
            "Value": [inr(lv["r2"]), inr(lv["r1"]), inr(lv["pivot"]), inr(lv["s1"]), inr(lv["s2"]),
                      f"{inr(lv['atr'])} ({lv['atr_pct']:.1f}%)", inr(stop), inr(target)]}))

    candle_chart(r["data"], f"{sym} - last 9 months", lv)

    st.subheader("How reliable has this been for this stock?")
    bt1, bt5 = signals.backtest(r["data"], 1), signals.backtest(r["data"], 5)
    if np.isnan(bt1["hit_rate"]):
        st.info("Not enough history for a backtest.")
    else:
        b1, b2, b3 = st.columns(3)
        b1.metric("Next-day direction hit rate", f"{bt1['hit_rate'] * 100:.0f}%",
                  f"{(bt1['hit_rate'] - bt1['base_rate']) * 100:+.0f} pts vs naive guess")
        b2.metric("5-day direction hit rate", f"{bt5['hit_rate'] * 100:.0f}%",
                  f"{(bt5['hit_rate'] - bt5['base_rate']) * 100:+.0f} pts vs naive guess")
        b3.metric("Signals tested", bt1["trades"])
        st.caption("Technical score only, last ~2 years (news history isn't available for backtests). "
                   "Near 50% or below the naive guess means the signal adds little for this stock - "
                   "treat it with caution.")

    st.subheader("Recent news")
    if not r["news"]:
        st.info("No headlines in the last 72 hours.")
    for it in r["news"][:20]:
        d = 1 if it["sentiment"] >= 0.15 else -1 if it["sentiment"] <= -0.15 else 0
        link = f"[{it['title']}]({it['link']})" if it["link"] else it["title"]
        st.markdown(f"{ARROW[d]} {link}  \n<small>{it['source']} · {it['age_hours']:.0f}h ago · "
                    f"tone {it['sentiment']:+.2f}</small>", unsafe_allow_html=True)


def page_options():
    st.header("Options (F&O) guide")
    st.warning("SEBI's study found about 9 in 10 individual F&O traders lose money. Prefer defined-risk "
               "spreads, size small, and never sell naked options without understanding unlimited risk.")
    sym = st.selectbox("Index", ["NIFTY", "BANKNIFTY", "FINNIFTY"])
    try:
        with st.spinner("Fetching option chain from NSE..."):
            chain, spot, expiries = opt.get_chain(sym)
    except Exception as e:
        st.error(f"Couldn't fetch NSE option chain ({type(e).__name__}). NSE sometimes blocks automated "
                 "requests - try Refresh in a minute, or open nseindia.com once in your browser first.")
        return
    if chain is None or chain.empty:
        st.error("Option chain came back empty (market closed or NSE changed its format).")
        return
    oc = opt.analyze_chain(chain, spot, sym)
    vix_df = market_px.get("India VIX")
    vix = float(vix_df["Close"].iloc[-1]) if vix_df is not None and len(vix_df) else None

    idx_px = data.get_prices(opt.INDEX_YAHOO[sym])
    idx_sig = signals.analyze(sym, idx_px, None, mood["score"]) if len(idx_px) else None
    # combine index technical signal with OI positioning
    view_score = (idx_sig["score"] if idx_sig else 0) * 0.75 + oc["pcr_dir"] * 0.25 * 0.5
    view = signals.classify(view_score)

    c = st.columns(6)
    c[0].metric("Spot", f"{oc['spot']:,.0f}")
    c[1].metric("PCR (OI)", f"{oc['pcr']:.2f}")
    c[2].metric("Max pain", f"{oc['max_pain']:,.0f}")
    c[3].metric("OI support", f"{oc['support']:,.0f}")
    c[4].metric("OI resistance", f"{oc['resistance']:,.0f}")
    c[5].metric("India VIX", f"{vix:.1f}" if vix else "n/a")
    st.caption(f"Nearest expiry: {expiries[0] if expiries else 'n/a'} · PCR reading: {oc['pcr_read']}")
    if oc["straddle"]:
        st.caption(f"ATM straddle costs {oc['straddle']:.0f} points → market expects roughly "
                   f"±{oc['straddle']:.0f} ({oc['straddle'] / oc['spot'] * 100:.1f}%) move by expiry.")

    st.markdown(f"**Directional view:** {badge(view)}", unsafe_allow_html=True)
    if idx_sig:
        with st.expander("Why this view"):
            for t, d in idx_sig["reasons"]:
                st.write(f"{ARROW[d]} {t}")
            st.write(f"{ARROW[oc['pcr_dir']]} Option positioning: {oc['pcr_read']}")

    idea = opt.strategy_idea(view, vix, oc)
    st.subheader(f"Strategy idea: {idea['name']}")
    st.write(idea["why"] + f" (Volatility regime: **{idea['vol']}**.)")
    for leg in idea["legs"]:
        st.code(leg, language=None)
    if idea.get("econ"):
        e = idea["econ"]
        st.write(f"Net premium: **{e['net']}** per unit · Max profit ≈ **{inr(e['max_profit'])}** · "
                 f"Max loss ≈ **{inr(e['max_loss'])}** per lot ({idea['lot']} units). "
                 "Based on last traded prices; actual fills will differ.")
        if e["max_profit"] > 0 and e["max_loss"] / e["max_profit"] > 4:
            st.warning("Risk is much larger than reward here - only worth it if the probability of "
                       "profit is high. Consider wider strikes or skipping.")
    st.caption(f"Lot sizes in this app: {opt.LOT_SIZES}. Lot sizes change - confirm on nseindia.com.")

    st.subheader("Open interest by strike")
    ch = oc["chain"]
    ch = ch[(ch["strike"] > oc["spot"] * 0.95) & (ch["strike"] < oc["spot"] * 1.05)]
    fig = go.Figure()
    fig.add_bar(x=ch["strike"], y=ch["ce_oi"], name="Call OI (resistance)", marker_color="#e06464")
    fig.add_bar(x=ch["strike"], y=ch["pe_oi"], name="Put OI (support)", marker_color="#38b26b")
    fig.add_vline(x=oc["spot"], line=dict(color="#2b6cb0", dash="dash"), annotation_text="Spot")
    fig.update_layout(barmode="group", height=380, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig, width="stretch")


def page_mf():
    st.header("Mutual funds")
    nifty = market_px.get("Nifty 50")
    climate = mf.investing_climate(data.get_prices("^NSEI", "5y") if not data.DEMO else nifty)
    st.info(f"**Investing climate: {climate['label']}.** {climate['advice']}")

    q = st.text_input("Search a fund", "parag parikh flexi cap direct")
    if not q:
        return
    results = mf.search(q)
    if not results:
        st.warning("No funds found (or mfapi.in unreachable).")
        return
    names = {r["schemeName"]: r["schemeCode"] for r in results[:40]}
    pick = st.selectbox("Choose the scheme (prefer 'Direct' + 'Growth')", list(names))
    with st.spinner("Loading NAV history..."):
        name, nav = mf.get_nav(names[pick])
    bench = data.get_prices("^NSEI", "max")["Close"] if not data.DEMO else nifty["Close"]
    a = mf.analyze(nav, bench)
    st.subheader(name)
    st.caption(f"Latest NAV {inr(nav.iloc[-1])} on {nav.index[-1].date()}")

    rr = pd.DataFrame({"Fund %": a["returns"], "Nifty 50 %": a["bench_returns"] or {}}).T.astype(float)
    st.dataframe(rr.style.format("{:.1f}", na_rep="-"), width="stretch")
    st.caption("1Y and longer are annualised (CAGR). Nifty 50 here is the price index (excludes dividends), "
               "so it slightly understates the true benchmark.")
    c = st.columns(4)
    c[0].metric("Volatility (1Y)", f"{a['volatility']:.1f}%" if a["volatility"] else "-")
    c[1].metric("Sharpe (1Y)", f"{a['sharpe']:.2f}" if a["sharpe"] is not None else "-")
    c[2].metric("Worst fall ever", f"{a['max_drawdown']:.0f}%")
    c[3].metric("Below its peak now", f"{a['current_drawdown']:.1f}%")
    if a["rolling3y"]:
        r3 = a["rolling3y"]
        st.caption(f"Rolling 3-year returns: worst {r3['min']:.1f}%, median {r3['median']:.1f}%, best {r3['max']:.1f}%.")
    st.subheader("Assessment")
    for t, d in a["flags"]:
        st.write(f"{ARROW[d]} {t}")
    if a["current_drawdown"] < -10:
        st.write("🟢 Fund is >10% below its peak - adding through SIP/tranches buys units cheaper.")

    fig = make_subplots(rows=2, cols=1, shared_xaxes=True, row_heights=[0.7, 0.3])
    fig.add_trace(go.Scatter(x=nav.index, y=nav, name="NAV"), 1, 1)
    fig.add_trace(go.Scatter(x=a["drawdown_series"].index, y=a["drawdown_series"], name="Drawdown %",
                             fill="tozeroy", line=dict(color="#e06464")), 2, 1)
    fig.update_layout(height=450, margin=dict(l=10, r=10, t=20, b=10))
    st.plotly_chart(fig, width="stretch")


def page_track():
    st.header("Track record - is this actually working?")
    st.write("Every signal the app shows is saved. After the next trading day it checks whether the "
             "stock moved in the predicted direction. Give it a few weeks before trusting it.")
    scan = st.session_state.get("scan", {})
    log_syms = set(scan)
    try:
        import sqlite3
        con = sqlite3.connect(config.DB_PATH)
        log_syms |= set(pd.read_sql("SELECT DISTINCT symbol FROM signals", con)["symbol"])
        con.close()
    except Exception:
        pass
    prices = data.get_many_prices(sorted(log_syms)) if log_syms else {}
    log = signals.grade_signals(prices)
    if log.empty:
        st.info("No signals logged yet. Run the scanner today and come back after the next session.")
        return
    graded = log[log["outcome"].isin(["hit", "miss"])]
    c = st.columns(3)
    c[0].metric("Signals logged", len(log))
    c[1].metric("Graded (non-neutral)", len(graded))
    c[2].metric("Hit rate", f"{(graded['outcome'] == 'hit').mean() * 100:.0f}%" if len(graded) else "-")
    if len(graded):
        by = graded.assign(hit=graded["outcome"] == "hit").groupby("signal")["hit"].agg(["mean", "count"])
        by["mean"] = (by["mean"] * 100).round(0)
        st.dataframe(by.rename(columns={"mean": "Hit rate %", "count": "Signals"}), width="stretch")
    st.dataframe(log, width="stretch", hide_index=True)


def page_about():
    st.header("How it works")
    st.markdown(f"""
**Signal = {config.WEIGHT_TECHNICAL:.0%} technicals + {config.WEIGHT_NEWS:.0%} news**, plus a small nudge from
the overall market mood. If a stock has no recent news, technicals count 100%.

**Technicals** (each scored -1 to +1): trend vs 20/50/200-day averages (30%), MACD momentum (25%),
RSI (20%, oversold = bullish, overbought = bearish), Bollinger stretch (10%), volume confirmation (15%).

**News**: headlines from the last {config.NEWS_LOOKBACK_HOURS} hours (Google News, Economic Times, Moneycontrol,
Mint, Business Standard), scored with a sentiment model tuned for market words (upgrade, probe, buyback...).
Newer headlines count more. Few headlines → score is pulled toward neutral.

**Market mood**: Nifty technicals, India VIX trend, overnight US markets, crude oil, market headlines.

**Labels**: |score| ≥ {config.SIGNAL_THRESHOLD} → Bullish/Bearish, ≥ {config.STRONG_THRESHOLD} → Strong.

**Honest limits**
- Short-term price moves are mostly noise. A good model is right maybe 52-58% of the time - useful only
  with disciplined stop-losses and position sizing.
- Headline sentiment misses context (e.g. "profit falls less than feared" can be bullish).
- Check the per-stock backtest and the Track record page before relying on any signal.

Tune everything in `config.py`.
""")


{"Market overview": page_market, "News radar": page_radar, "Stock scanner": page_scanner, "Stock deep-dive": page_deepdive,
 "Options (F&O)": page_options, "Mutual funds": page_mf, "Track record": page_track,
 "How it works": page_about}[page]()
