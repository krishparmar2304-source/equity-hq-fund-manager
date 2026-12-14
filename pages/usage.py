"""Usage (project report, Figure 3.14): health of the external data sources and how much each
feature is being used. Sources are only contacted when you press the check button."""
import os
import time

import requests
import streamlit as st

from fm import ai, db, ui

ui.page_header("Usage", "Health of the free data sources the app relies on, and how much of each feature you use.")

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36"}
SOURCES = [
    ("Yahoo Finance", "Prices, sectors, results dates", "https://query1.finance.yahoo.com/v8/finance/chart/%5ENSEI?range=1d"),
    ("mfapi.in (AMFI)", "Mutual-fund NAV history", "https://api.mfapi.in/mf/119551/latest"),
    ("NSE", "IPO dates, price bands, subscription", "https://www.nseindia.com/"),
    ("ipowatch.in", "Grey-market premium (unofficial)", "https://ipowatch.in/"),
    ("Google News", "Portfolio headlines", "https://news.google.com/rss/search?q=NIFTY&hl=en-IN&gl=IN&ceid=IN:en"),
]


def check(url):
    t0 = time.time()
    try:
        r = requests.get(url, headers=UA, timeout=10)
        return r.status_code < 400, f"HTTP {r.status_code} · {int((time.time() - t0) * 1000)} ms"
    except Exception as e:
        return False, type(e).__name__


# ---------------------------------------------------------------- resource health
with st.container(border=True, key="card_health"):
    top = st.columns([4, 1.3], vertical_alignment="center")
    top[0].html('<div class="fm-h">External resources</div>')
    if top[1].button("Check now", icon=":material/network_check:", width="stretch"):
        st.session_state["health"] = {name: check(url) for name, _, url in SOURCES}
        st.session_state["health_at"] = time.time()
    res = st.session_state.get("health", {})
    rows = []
    for name, use, _ in SOURCES:
        if name in res:
            ok, note = res[name]
            dot = f'<span class="fm-dot{"" if ok else " red"}"></span>{"Up" if ok else "Not reachable"}'
        else:
            dot, note = f'<span class="fm-dot amber"></span>Not checked', ""
        rows.append(f'<tr><td class="l"><b>{name}</b></td><td class="l muted">{use}</td><td class="l">{dot}</td>'
                    f'<td class="muted">{note}</td></tr>')
    key_set = bool(ai.api_key())
    gem = (f'<span class="fm-dot{"" if key_set else " amber"}"></span>{"Key saved" if key_set else "No key yet"}')
    rows.append(f'<tr><td class="l"><b>Google Gemini</b></td><td class="l muted">Stock Analysis chat, screenshot import '
                f'(free tier)</td><td class="l">{gem}</td><td class="muted">set on Settings</td></tr>')
    st.html('<table class="fm-table"><thead><tr><th class="l">Resource</th><th class="l">Used for</th>'
            '<th class="l">Status</th><th>Detail</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table>")
    if "health_at" in st.session_state:
        st.caption(f"Checked {ui.ago(st.session_state['health_at'])}.")

# ---------------------------------------------------------------- feature usage
count = lambda t: db.query(f"SELECT COUNT(*) AS n FROM {t}")[0]["n"]
features = [
    ("Transactions", count("txns")), ("Dividends", count("dividends")), ("SIPs", count("sips")),
    ("Lump sums", count("mf_lumpsum")), ("Headlines saved", count("news")), ("AI chats saved", count("analysis_chats")),
    ("Stocks watched", count("watchlist")), ("IPOs watched", count("ipo_watch")),
    ("IPO applications", count("ipo_applications")), ("GMP snapshots", count("ipo_gmp_history")),
]
size_kb = os.path.getsize(db.DB_PATH) / 1024 if os.path.exists(db.DB_PATH) else 0
st.html('<div class="fm-h" style="margin:18px 0 10px">Features</div>' + ui.kpi_grid(
    [ui.kpi(n, f"{v:,}") for n, v in features] + [ui.kpi("Database size", f"{size_kb:,.0f} KB", os.path.basename(db.DB_PATH))],
    columns=4))
