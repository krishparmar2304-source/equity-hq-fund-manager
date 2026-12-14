import datetime as dt

import pandas as pd
import streamlit as st

from fm import cached, db, market, ui

ui.page_header("Watchlist", "Stocks you're thinking about, with your own buy and sell prices")

with st.form("add_watch", clear_on_submit=True):
    c = st.columns([2, 1, 1, 3])
    sym = c[0].text_input("NSE symbol")
    tb = c[1].number_input("Buy below ₹", min_value=0.0, step=1.0)
    ts = c[2].number_input("Sell above ₹", min_value=0.0, step=1.0)
    note = c[3].text_input("Why are you watching it?")
    if st.form_submit_button("Add / update"):
        s = market.clean_symbol(sym)
        if s:
            db.execute("INSERT OR REPLACE INTO watchlist(symbol,target_buy,target_sell,note,added_at) VALUES(?,?,?,?,?)",
                       (s, tb or None, ts or None, note, str(dt.date.today())))
            st.cache_data.clear()

wl = db.query("SELECT * FROM watchlist ORDER BY added_at DESC")
if not wl:
    st.info("Your watchlist is empty.")
    st.stop()

q = cached.quotes(tuple(w["symbol"] for w in wl))
hist = cached.history(tuple(w["symbol"] for w in wl), dt.date.today() - dt.timedelta(days=380))
rows = []
for w in wl:
    r = q[q.symbol == w["symbol"]]
    p = r.price.iloc[0] if len(r) else None
    s = hist[w["symbol"]].dropna() if w["symbol"] in hist else pd.Series(dtype=float)
    hi = s.max() if len(s) else None
    status = ""
    if p and w["target_buy"] and p <= w["target_buy"]:
        status = "🟢 At your buy price"
    elif p and w["target_sell"] and p >= w["target_sell"]:
        status = "🔴 At your sell price"
    elif p and w["target_buy"]:
        status = f"{(p / w['target_buy'] - 1) * 100:.1f}% above buy price"
    rows.append({"Stock": w["symbol"], "Price": p, "Today": r.day_change_pct.iloc[0] if len(r) else None,
                 "1Y high": hi, "From high": (p / hi - 1) * 100 if p and hi else None,
                 "Buy below": w["target_buy"], "Sell above": w["target_sell"], "Status": status,
                 "Note": w["note"], "Added": w["added_at"]})
df = pd.DataFrame(rows)
st.dataframe(ui.styled(df, money=["Price", "1Y high", "Buy below", "Sell above"], pcts=["Today", "From high"],
                       pnl_cols=["Today"]), hide_index=True, width="stretch")

rm = st.selectbox("Remove a stock", [None] + df.Stock.tolist(), format_func=lambda s: s or "–")
if rm and st.button("Remove"):
    db.execute("DELETE FROM watchlist WHERE symbol=?", (rm,))
    st.rerun()
