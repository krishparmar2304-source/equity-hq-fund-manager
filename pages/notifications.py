"""Notifications: every reminder the app has worked out from your own data."""
import datetime as dt

import streamlit as st

from fm import notify, ui

ui.page_header("Notifications", "Results dates, SIP instalments, IPO dates, watchlist prices and concentration warnings.")

items = notify.items()
kinds = sorted({i["kind"] for i in items})
pick = st.pills("Show", kinds, selection_mode="multi", key="notif_kinds") if kinds else []
if pick:
    items = [i for i in items if i["kind"] in pick]

if not items:
    st.info("Nothing due in the next two weeks.", icon=":material/notifications_off:")
    st.stop()

today = dt.date.today()
with st.container(border=True, key="card_notifs"):
    for i in items:
        d = i["date"]
        when = "Today" if d == today else ("Tomorrow" if d == today + dt.timedelta(days=1) else f"{d.day} {d:%b}")
        c = st.columns([0.35, 6, 1.2], vertical_alignment="center")
        c[0].markdown(i["icon"])
        c[1].markdown(i["text"])
        c[2].caption(f"{i['kind']} · {when}")
