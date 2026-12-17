"""Home, Explore, Stock and Watchlist pages."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

import config
import store
import ui
from core import decision, events

IST = timezone(timedelta(hours=5, minutes=30))
PLOT_CFG = {"displayModeBar": False, "scrollZoom": False}


def _universe() -> tuple[str, ...]:
    return tuple(dict.fromkeys(ui.get_watchlist() + config.NIFTY50))


def market_status() -> str:
    now = datetime.now(IST)
    if now.weekday() >= 5:
        return "Market closed (weekend)"
    t = now.hour * 60 + now.minute
    if 9 * 60 + 15 <= t < 15 * 60 + 30:
        return "🟢 Market open"
    if t < 9 * 60 + 15:
        return "Pre-open · market opens 9:15 am"
    return "Market closed · outlook is for the next session"


def market_header(px, mood):
    items = []
    for name in ["Nifty 50", "Bank Nifty", "India VIX", "USD/INR", "S&P 500", "Crude oil", "Gold"]:
        df = px.get(name)
        if df is not None and len(df) > 1:
            items.append((name, df["Close"].iloc[-1], (df["Close"].iloc[-1] / df["Close"].iloc[-2] - 1) * 100))
    ui.strip(items)


def mood_gauge(score: float):
    fig = go.Figure(go.Indicator(
        mode="gauge", value=score,
        gauge={"axis": {"range": [-1, 1], "tickvals": [-1, 0, 1], "ticktext": ["Bearish", "Neutral", "Bullish"],
                        "tickfont": {"size": 11}},
               "bar": {"color": "#44475b", "thickness": 0.18},
               "steps": [{"range": [-1, -0.15], "color": "#fbd8cf"}, {"range": [-0.15, 0.15], "color": "#ececf0"},
                         {"range": [0.15, 1], "color": "#c4eee3"}],
               "borderwidth": 0}))
    fig.update_layout(height=180, margin=dict(l=45, r=45, t=15, b=5), paper_bgcolor="rgba(0,0,0,0)")
    return fig


def _loading(msg):
    return st.spinner(msg)


# ---------------------------------------------------------------------------
def page_home():
    with _loading("Loading live market data..."):
        px, news, mood = store.market()
    now = datetime.now(IST)
    st.markdown(f"<h1 style='margin-bottom:0'>Today's outlook</h1><div style='color:{ui.MUTED};font-size:13px'>"
                f"{now:%A, %d %b %Y · %I:%M %p} IST · {market_status()}</div>", unsafe_allow_html=True)
    st.write("")
    market_header(px, mood)

    lbl = mood["label"]
    tone = ("likely to trade positive" if "ullish" in lbl else
            "under pressure" if "earish" in lbl else "likely to stay range-bound")
    c1, c2 = st.columns([1.2, 1])
    with c1:
        st.markdown(f"<div class='sp-hero'><div style='font-size:12px;color:{ui.MUTED}'>MARKET MOOD · NEXT SESSION</div>"
                    f"<div style='font-size:24px;font-weight:700;color:{ui.color_for(mood['score'])}'>{lbl}</div>"
                    f"<div style='color:{ui.TEXT};font-size:14px'>Market is {tone}.</div>{ui.mood_bar(mood['score'])}</div>",
                    unsafe_allow_html=True)
    with c2:
        st.markdown(ui.reasons_html([(f"{n}: {'positive' if s > 0.1 else 'negative' if s < -0.1 else 'neutral'}",
                                      1 if s > 0.1 else -1 if s < -0.1 else 0) for n, s, _ in mood["parts"]]),
                    unsafe_allow_html=True)

    with _loading("Scanning Nifty 50 + your watchlist (news + charts)... first load takes ~30 s"):
        res = store.scan(_universe())
    if not res:
        st.error("Couldn't load stock data right now. Pull down to refresh in a minute.")
        return
    buys = sorted([x for x in res if x["v"]["action"] == "BUY"], key=lambda x: -x["r"]["score"])
    sells = sorted([x for x in res if x["v"]["action"] == "SELL"], key=lambda x: x["r"]["score"])

    ui.section(f"Top buy ideas for the next 1-5 sessions · {len(buys)} found")
    if buys:
        ui.card_grid([ui.stock_card(x["r"], x["v"]) for x in buys[:6]])
    else:
        st.info("No strong buy setups today. Sitting out is a valid decision.")

    ui.section(f"Avoid / weak stocks · {len(sells)} found")
    if sells:
        ui.card_grid([ui.stock_card(x["r"], x["v"]) for x in sells[:6]])
    else:
        st.caption("No clearly weak stocks right now.")

    wl = set(ui.get_watchlist())
    mine = [x for x in res if x["r"]["symbol"] in wl]
    if mine:
        ui.section("Your watchlist")
        ui.card_grid([ui.stock_card(x["r"], x["v"]) for x in mine])

    ui.section("Market headlines")
    items = (mood.get("news") or [])[:6]
    st.markdown("".join(ui.news_item(h["title"], h["link"], h["source"], h["age_hours"], h["sentiment"])
                        for h in items) or "<i>No headlines loaded.</i>", unsafe_allow_html=True)
    st.markdown(f"<a href='./news' target='_self' style='color:{ui.BLUE};font-weight:600'>"
                "See all news & sector outlook →</a>", unsafe_allow_html=True)
    ui.disclaimer()


# ---------------------------------------------------------------------------
def page_explore():
    st.markdown("<h1>Explore</h1>", unsafe_allow_html=True)
    with _loading("Scanning stocks... first load takes ~30 s"):
        res = store.scan(_universe())
    if not res:
        st.error("Couldn't load stock data right now.")
        return
    sector_of = {s: sec for sec, syms in events.SECTORS.items() for s in syms}
    df = pd.DataFrame([{"Symbol": x["r"]["symbol"], "Name": config.name_of(x["r"]["symbol"]),
                        "Sector": sector_of.get(x["r"]["symbol"], "Other"), "Action": x["v"]["action"],
                        "Score": x["r"]["score"], "Price": x["r"]["close"], "1D %": x["r"]["change_pct"],
                        "5D %": x["r"]["change5_pct"], "Confidence": x["r"]["confidence"], "RSI": x["r"]["rsi"],
                        "News": x["r"]["news_score"], "Headlines": x["r"]["news_count"]} for x in res])

    mode = st.segmented_control("Heatmap colour", ["Signal for next session", "Today's change"],
                                default="Signal for next session")
    col = "Score" if mode != "Today's change" else "1D %"
    rng = 0.6 if col == "Score" else 3
    secs = list(df["Sector"].unique())
    fig = go.Figure(go.Treemap(
        labels=list(df["Symbol"]) + secs + ["All stocks"],
        parents=list(df["Sector"]) + ["All stocks"] * len(secs) + [""],
        values=[1] * len(df) + [0] * len(secs) + [0], branchvalues="remainder",
        marker=dict(colors=[ui.heat(x, rng) for x in df[col]] + ["#ffffff"] * (len(secs) + 1)),
        customdata=[[a, f"{c:+.2f}", f"{sc:+.2f}"] for a, c, sc in zip(df["Action"], df["1D %"], df["Score"])]
                   + [["", "", ""]] * (len(secs) + 1),
        texttemplate="<b>%{label}</b><br>%{customdata[0]}<br>%{customdata[1]}%",
        hovertemplate="<b>%{label}</b><br>%{customdata[0]} · score %{customdata[2]}<br>Today %{customdata[1]}%<extra></extra>",
    ))
    fig.update_traces(root_color="white", marker_line_color="white", marker_line_width=1.5,
                      tiling_pad=2, pathbar_visible=False)
    fig.update_layout(height=520, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="white")
    st.plotly_chart(fig, width="stretch", config=PLOT_CFG, theme=None)

    c1, c2, c3 = st.columns([1.3, 1, 1])
    show = c1.segmented_control("Show", ["All", "BUY", "SELL", "WAIT"], default="All")
    sort = c2.selectbox("Sort by", ["Strongest signal", "Top gainers today", "Top losers today", "Most news"])
    sec = c3.selectbox("Sector", ["All sectors"] + sorted(df["Sector"].unique()))
    pick = [x for x in res if (show in (None, "All") or x["v"]["action"] == show)
            and (sec == "All sectors" or sector_of.get(x["r"]["symbol"], "Other") == sec)]
    key = {"Strongest signal": lambda x: -abs(x["r"]["score"]), "Top gainers today": lambda x: -x["r"]["change_pct"],
           "Top losers today": lambda x: x["r"]["change_pct"], "Most news": lambda x: -x["r"]["news_count"]}[sort]
    pick.sort(key=key)
    st.caption(f"{len(pick)} stocks · tap a card for the full analysis")
    ui.card_grid([ui.stock_card(x["r"], x["v"]) for x in pick])
    ui.disclaimer()


# ---------------------------------------------------------------------------
def _price_chart(d: pd.DataFrame, tf: str, pro: bool):
    days = {"1W": 7, "1M": 31, "3M": 92, "6M": 183, "1Y": 366, "3Y": 1100, "5Y": 1830}[tf]
    d = d[d.index >= d.index[-1] - pd.Timedelta(days=days)]
    up = d["Close"].iloc[-1] >= d["Close"].iloc[0]
    colr = ui.GREEN if up else ui.RED
    if not pro:
        fig = go.Figure(go.Scatter(x=d.index, y=d["Close"], mode="lines", line=dict(color=colr, width=2),
                                   fill="tozeroy", fillcolor=("rgba(0,179,134,0.08)" if up else "rgba(235,91,60,0.08)"),
                                   hovertemplate="%{x|%d %b %Y}<br>₹%{y:,.2f}<extra></extra>"))
        lo, hi = d["Close"].min(), d["Close"].max()
        pad = (hi - lo) * 0.08 or 1
        fig.update_yaxes(range=[lo - pad, hi + pad])
        fig.update_layout(height=300)
    else:
        fig = make_subplots(rows=3, cols=1, shared_xaxes=True, row_heights=[0.62, 0.19, 0.19], vertical_spacing=0.03)
        fig.add_trace(go.Candlestick(x=d.index, open=d["Open"], high=d["High"], low=d["Low"], close=d["Close"],
                                     increasing_line_color=ui.GREEN, decreasing_line_color=ui.RED, name="Price"), 1, 1)
        for c, cc in (("SMA20", "#f6ad55"), ("SMA50", "#5367ff"), ("SMA200", "#9f7aea")):
            fig.add_trace(go.Scatter(x=d.index, y=d[c], name=c, line=dict(width=1.2, color=cc)), 1, 1)
        fig.add_trace(go.Bar(x=d.index, y=d["MACD_hist"], name="MACD",
                             marker_color=np.where(d["MACD_hist"] >= 0, ui.GREEN, ui.RED)), 2, 1)
        fig.add_trace(go.Scatter(x=d.index, y=d["RSI"], name="RSI", line=dict(color="#5367ff", width=1.4)), 3, 1)
        for y, c in ((70, ui.RED), (30, ui.GREEN)):
            fig.add_hline(y=y, line=dict(color=c, dash="dot", width=1), row=3, col=1)
        fig.update_layout(height=520, xaxis_rangeslider_visible=False, showlegend=True,
                          legend=dict(orientation="h", y=1.04, font=dict(size=10)))
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0), plot_bgcolor="#fff", paper_bgcolor="#fff",
                      dragmode=False, hovermode="x unified" if pro else "closest")
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor="#f1f1f4", side="right")
    if pro:
        fig.update_xaxes(rangebreaks=[dict(bounds=["sat", "mon"])])
    st.plotly_chart(fig, width="stretch", config=PLOT_CFG)


def page_stock():
    all_syms = list(_universe())
    qs = st.query_params.get("s")
    if qs:
        st.session_state["symbol"] = qs.upper()
    cur = st.session_state.get("symbol", all_syms[0])
    opts = all_syms if cur in all_syms else [cur] + all_syms
    sel = st.selectbox("Search stock", opts, index=opts.index(cur),
                       format_func=lambda s: f"{config.name_of(s)} ({s})", label_visibility="collapsed")
    with st.expander("Not in the list? Type any NSE symbol"):
        typed = st.text_input("NSE symbol", placeholder="e.g. IRCTC, ZYDUSLIFE, DMART").strip().upper()
        if typed:
            sel = typed
    if sel != cur:
        st.session_state["symbol"] = sel
        st.query_params["s"] = sel
    sym = sel

    with _loading(f"Analysing {sym} (live price + news)..."):
        res = store.stock(sym)
    if not res:
        st.error(f"No price data for **{sym}**. Check the NSE symbol (e.g. HDFCBANK, M&M).")
        return
    r, v, bt1, bt5 = res["r"], res["v"], res["bt1"], res["bt5"]

    # ---- header
    wl = ui.get_watchlist()
    h1, h2 = st.columns([4, 1.2])
    with h1:
        st.markdown(f"<div style='color:{ui.MUTED};font-size:13px'>{sym} · NSE · as of {r['as_of']:%d %b %Y}</div>"
                    f"<div style='font-size:20px;font-weight:600;color:{ui.TEXT}'>{ui.esc(config.name_of(sym))}</div>"
                    f"<div class='sp-hero' style='border:none;padding:4px 0'><span class='big'>{ui.fmt_px(r['close'])}</span>"
                    f" &nbsp;<span style='font-size:15px'>{ui.chg(r['change_pct'])} today · {ui.chg(r['change5_pct'])} 5D</span></div>",
                    unsafe_allow_html=True)
    with h2:
        st.write("")
        if sym in wl:
            if st.button("★ In watchlist", width="stretch"):
                ui.save_watchlist([s for s in wl if s != sym])
                st.rerun()
        elif st.button("☆ Add to watchlist", width="stretch", type="primary"):
            ui.save_watchlist(wl + [sym])
            st.rerun()

    c1, c2 = st.columns([1, 1.6])
    with c2:
        tf = st.segmented_control("Range", ["1W", "1M", "3M", "6M", "1Y", "3Y", "5Y"], default="6M",
                                  label_visibility="collapsed") or "6M"
        pro = st.toggle("Pro chart (candles + indicators)", value=False)
        _price_chart(r["data"], tf, pro)
    with c1:
        act = {"BUY": "BUY", "SELL": "SELL / AVOID", "WAIT": "WAIT"}[v["action"]]
        colr = ui.GREEN if v["action"] == "BUY" else ui.RED if v["action"] == "SELL" else ui.GREY
        kv = (f"<div><span>Entry range</span><b>{ui.fmt_px(v['entry_lo'])}–{v['entry_hi']:,.0f}</b></div>"
              f"<div><span>Stop-loss</span><b style='color:{ui.RED}'>{ui.fmt_px(v['stop'])}</b></div>"
              f"<div><span>Target 1</span><b style='color:{ui.GREEN}'>{ui.fmt_px(v['t1'])}</b></div>"
              f"<div><span>Reward : risk</span><b>{v['rr']:.1f} : 1</b></div>"
              if v["action"] != "WAIT" else
              f"<div><span>Support</span><b>{ui.fmt_px(r['levels']['s1'])}</b></div>"
              f"<div><span>Resistance</span><b>{ui.fmt_px(r['levels']['r1'])}</b></div>"
              f"<div><span>RSI</span><b>{r['rsi']:.0f}</b></div>"
              f"<div><span>Daily move</span><b>±{r['levels']['atr_pct']:.1f}%</b></div>")
        st.markdown(f"<div class='sp-verdict {v['action']}'><div style='font-size:12px;color:{ui.MUTED}'>"
                    f"VERDICT · NEXT 1-5 SESSIONS</div><div class='act' style='color:{colr}'>{act}</div>"
                    f"<div class='hl'>{ui.esc(v['headline'])}</div>"
                    f"<div style='font-size:12px;color:{ui.MUTED};margin-top:10px'>Signal strength · "
                    f"{r['confidence']} confidence</div>{ui.bar(v['strength'], colr)}"
                    f"<div class='sp-kv'>{kv}</div>"
                    f"<div style='font-size:12px;color:{ui.MUTED};margin-top:10px'>{ui.esc(v['note'])}</div></div>",
                    unsafe_allow_html=True)
        if v["action"] != "WAIT":
            st.markdown(ui.ladder(v), unsafe_allow_html=True)

    tabs = st.tabs(["Why", "News", "Position size", "Reliability", "Levels"])
    with tabs[0]:
        good = [x for x in r["reasons"] if x[1] > 0]
        bad = [x for x in r["reasons"] if x[1] < 0]
        neu = [x for x in r["reasons"] if x[1] == 0]
        a, b = st.columns(2)
        a.markdown(f"**👍 In favour ({len(good)})**" + ui.reasons_html(good), unsafe_allow_html=True)
        b.markdown(f"**👎 Against ({len(bad)})**" + ui.reasons_html(bad), unsafe_allow_html=True)
        if neu:
            st.markdown(ui.reasons_html(neu), unsafe_allow_html=True)
        st.caption(f"Technical score {r['tech_score']:+.2f} · News score {r['news_score']:+.2f} "
                   f"({r['news_count']} headlines) · Combined {r['score']:+.2f}")
    with tabs[1]:
        if not r["news"]:
            st.info("No headlines about this stock in the last 72 hours - the call is based on the chart only.")
        st.markdown("".join(ui.news_item(h["title"], h["link"], h["source"], h["age_hours"], h["sentiment"])
                            for h in r["news"][:20]), unsafe_allow_html=True)
    with tabs[2]:
        st.caption("How many shares to buy so that hitting the stop-loss costs only a small, fixed part of your capital.")
        a, b = st.columns(2)
        cap = a.number_input("Your trading capital (₹)", min_value=1000, value=100000, step=5000)
        riskp = b.slider("Max loss per trade (% of capital)", 0.25, 3.0, 1.0, 0.25)
        entry = v["entry"]
        stop = v["stop"] if v["action"] != "SELL" else v["entry"] - abs(v["entry"] - v["stop"])
        ps = decision.position_size(cap, riskp, entry, stop)
        ui.tiles([("Quantity", f"{ps['qty']} shares"), ("Amount to invest", f"₹{ps['invest']:,.0f}"),
                  ("Loss if stop hit", f"₹{ps['max_loss']:,.0f}", "", ui.RED),
                  ("Profit at target 1", f"₹{ps['qty'] * abs(v['t1'] - entry):,.0f}", "", ui.GREEN)], 4)
        if v["action"] != "BUY":
            st.caption("Shown for a buy at the current price. The current verdict is not BUY.")
    with tabs[3]:
        if np.isnan(bt1["hit_rate"]):
            st.info("Not enough history to test.")
        else:
            e1, e5 = bt1["hit_rate"] - bt1["base_rate"], bt5["hit_rate"] - bt5["base_rate"]
            ui.tiles([("Right on next day", f"{bt1['hit_rate'] * 100:.0f}%", f"{e1 * 100:+.0f} pts vs guessing",
                       ui.color_for(e1)),
                      ("Right over 5 days", f"{bt5['hit_rate'] * 100:.0f}%", f"{e5 * 100:+.0f} pts vs guessing",
                       ui.color_for(e5)),
                      ("Signals tested", bt1["trades"])], 3)
            edge = bt1["hit_rate"] - bt1["base_rate"]
            msg = ("The chart signals have had a real edge on this stock." if edge > 0.03 else
                   "The chart signals have been close to a coin toss on this stock - rely on them less." if edge > -0.03 else
                   "The chart signals have done worse than guessing on this stock - the verdict is set to WAIT.")
            st.markdown(f"**{msg}**")
            st.caption("Tested on the chart (technical) part of the signal over the past years. "
                       "News can't be back-tested because old headlines aren't available.")
    with tabs[4]:
        lv = r["levels"]
        st.dataframe(pd.DataFrame({
            "Level": ["Resistance 2", "Resistance 1", "Pivot", "Support 1", "Support 2", "20-day high", "20-day low",
                      "Average daily move"],
            "Price": [lv["r2"], lv["r1"], lv["pivot"], lv["s1"], lv["s2"], lv["high20"], lv["low20"], lv["atr"]]})
            .style.format({"Price": "₹{:,.2f}"}), hide_index=True, width="stretch")
    ui.disclaimer()


# ---------------------------------------------------------------------------
def page_watchlist():
    st.markdown("<h1>My watchlist</h1>", unsafe_allow_html=True)
    wl = ui.get_watchlist()
    choices = sorted(set(config.NIFTY50) | set(wl))
    new = st.multiselect("Stocks", choices, default=wl, format_func=lambda s: f"{config.name_of(s)} ({s})",
                         label_visibility="collapsed", placeholder="Add stocks...")
    c1, c2 = st.columns([3, 1])
    extra = c1.text_input("Add any NSE symbol", placeholder="e.g. IRCTC", label_visibility="collapsed").strip().upper()
    if c2.button("Add", width="stretch") and extra:
        new = list(dict.fromkeys(new + [extra]))
    if new != wl:
        ui.save_watchlist(new)
        st.rerun()
    if not new:
        st.info("Your watchlist is empty. Add stocks above.")
        return
    with _loading("Analysing your stocks..."):
        res = store.scan(tuple(new))
    order = {"BUY": 0, "SELL": 1, "WAIT": 2}
    res = sorted(res, key=lambda x: (order[x["v"]["action"]], -abs(x["r"]["score"])))
    missing = set(new) - {x["r"]["symbol"] for x in res}
    if missing:
        st.caption("No data for: " + ", ".join(sorted(missing)))
    ui.card_grid([ui.stock_card(x["r"], x["v"]) for x in res])
    st.caption("Your watchlist is saved on the app server. If the app restarts it resets to the list in config.py, "
               "so add your favourites there too.")
    ui.disclaimer()
