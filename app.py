"""StockPulse India - news + chart based outlook for Indian stocks, options and mutual funds.

Run locally:  streamlit run app.py
"""
import streamlit as st

st.set_page_config(page_title="StockPulse India", page_icon="📈", layout="wide",
                   initial_sidebar_state="collapsed")

import ui  # noqa: E402
import views_main as vm  # noqa: E402
import views_more as vx  # noqa: E402
from core import data  # noqa: E402

ui.inject_css()
if data.DEMO:
    st.warning("Demo mode: simulated data. Remove the STOCKPULSE_DEMO setting for live data.")

pages = [
    st.Page(vm.page_home, title="Home", icon=":material/home:", default=True),
    st.Page(vm.page_explore, title="Explore", icon=":material/grid_view:", url_path="explore"),
    st.Page(vm.page_stock, title="Stock", icon=":material/query_stats:", url_path="stock"),
    st.Page(vx.page_news, title="News", icon=":material/newspaper:", url_path="news"),
    st.Page(vx.page_fno, title="F&O", icon=":material/candlestick_chart:", url_path="fno"),
    st.Page(vx.page_funds, title="Mutual funds", icon=":material/savings:", url_path="funds"),
    st.Page(vm.page_watchlist, title="Watchlist", icon=":material/bookmark:", url_path="watchlist"),
    st.Page(vx.page_track, title="Track record", icon=":material/fact_check:", url_path="track"),
    st.Page(vx.page_help, title="How it works", icon=":material/help:", url_path="help"),
]
nav = st.navigation(pages, position="top")
ui.PAGES["stock"] = pages[2]

with st.sidebar:
    st.markdown("### 📈 StockPulse India")
    if st.button("↻ Refresh live data", width="stretch"):
        st.cache_data.clear()
        data._cache.clear()
        st.rerun()
    st.caption("Data refreshes automatically every 15 minutes.")

ui.tabbar(nav.url_path)
nav.run()
