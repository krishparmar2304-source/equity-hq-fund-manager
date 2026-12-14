"""Equity HQ – Fund Manager.  Start it with start.bat (Windows) or:  streamlit run app.py"""
import streamlit as st

from fm import db, ui

st.set_page_config(page_title="Equity HQ · Fund Manager", page_icon="📈", layout="wide")
db.init_db()
ui.apply_theme()
ui.demo_banner()

# Sidebar sections as in the project report (Figures 3.4-3.6): Overview, Portfolio, IPO, System
pages = {
    "Overview": [
        st.Page("pages/dashboard.py", title="Dashboard", icon=":material/space_dashboard:", default=True),
        st.Page("pages/tradebook.py", title="Tradebook", icon=":material/receipt_long:"),
        st.Page("pages/import_data.py", title="Importfolio", icon=":material/download:"),
    ],
    "Portfolio": [
        st.Page("pages/holdings.py", title="Holdings", icon=":material/work:"),
        st.Page("pages/sips.py", title="SIPs", icon=":material/calendar_month:"),
        st.Page("pages/news.py", title="Portfolio News", icon=":material/newspaper:"),
        st.Page("pages/analysis.py", title="Stock Analysis", icon=":material/chat_bubble:"),
        st.Page("pages/watchlist.py", title="Watchlist", icon=":material/visibility:"),
    ],
    "IPO": [
        st.Page("pages/ipos.py", title="IPOs", icon=":material/rocket_launch:"),
        st.Page("pages/allotment.py", title="IPO Allotment", icon=":material/fact_check:"),
    ],
    "System": [
        st.Page("pages/notifications.py", title="Notifications", icon=":material/notifications:"),
        st.Page("pages/usage.py", title="Usage", icon=":material/bolt:"),
        st.Page("pages/settings.py", title="Settings & Backup", icon=":material/settings:"),
    ],
}

st.navigation(pages).run()
