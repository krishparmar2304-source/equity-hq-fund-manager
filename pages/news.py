import datetime as dt

import pandas as pd
import streamlit as st

from fm import cached, db, market, news, ui

ui.page_header("Portfolio News", "Latest headlines for the stocks you hold and watch (Google News)")

h = cached.holdings()
held = h.symbol.tolist() if not h.empty else []
watch = [w["symbol"] for w in db.query("SELECT symbol FROM watchlist")]
symbols = list(dict.fromkeys(held + watch))
if not symbols:
    st.info("Add stocks to your portfolio or watchlist to see their news.")
    st.stop()

meta = market.get_meta(symbols)
auto_hours = 6

c = st.columns([1, 1, 2])
force = c[0].button("🔄 Fetch latest news", type="primary")
days = c[1].selectbox("Show last", [3, 7, 30], index=1, format_func=lambda d: f"{d} days")

stale = [s for s in symbols if not news.last_fetch(s) or
         dt.datetime.now() - news.last_fetch(s) > dt.timedelta(hours=auto_hours)]
todo = symbols if force else stale
if todo:
    bar = st.progress(0.0, text="Fetching headlines…")
    for i, s in enumerate(todo):
        news.fetch(s, meta[s]["name"] or s)
        bar.progress((i + 1) / len(todo), text=f"Fetching headlines… {s}")
    bar.empty()
    news.prune()

pick = c[2].multiselect("Only these stocks", symbols)
df = news.headlines(pick or symbols, days=days)
if df.empty:
    st.caption("No headlines found for this period.")
    st.stop()

st.caption(f"News refreshes automatically when older than {auto_hours} hours. Headlines are from many publishers; read critically.")
for sym, grp in df.groupby("symbol", sort=False):
    with st.expander(f"**{sym}** · {meta.get(sym, {}).get('name', sym)} ({len(grp)})", expanded=len(pick) == 1):
        for _, r in grp.head(15).iterrows():
            when = ""
            try:
                when = pd.Timestamp(r.published).strftime("%d %b, %H:%M")
            except Exception:
                pass
            st.markdown(f"- [{r.title}]({r.link})  \n  <small>{r.source or ''} · {when}</small>", unsafe_allow_html=True)
