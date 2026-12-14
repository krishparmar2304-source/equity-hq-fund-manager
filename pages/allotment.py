import datetime as dt

import pandas as pd
import streamlit as st

from fm import db, ipo, ui
from fm.ui import inr

ui.page_header("IPO Allotment", "Track the IPOs you applied for and check allotment")

st.info("🔒 Check allotment on the registrar's own website using your PAN. This app **never stores your PAN**.", icon="ℹ️")
with st.expander("Registrar allotment pages", expanded=False):
    st.caption("The registrar is named in the IPO's offer document and on most IPO news pages.")
    for name, url in ipo.REGISTRARS.items():
        st.markdown(f"- [{name}]({url})")

with st.form("add_app", clear_on_submit=True):
    st.write("**Add an application**")
    c = st.columns(4)
    name = c[0].text_input("IPO name")
    board = c[1].selectbox("Board", ["main", "sme"])
    cat = c[2].selectbox("Category", ["Retail", "sHNI", "bHNI", "Employee", "Shareholder"])
    reg = c[3].selectbox("Registrar", [""] + list(ipo.REGISTRARS))
    c = st.columns(3)
    lots = c[0].number_input("Lots applied", 1, 1000, 1)
    price = c[1].number_input("Issue price ₹", min_value=0.0)
    amt = c[2].number_input("Amount blocked ₹", min_value=0.0)
    if st.form_submit_button("Add") and name:
        db.execute("INSERT INTO ipo_applications(name,board,category,registrar,applied_on,lots,amount,issue_price) VALUES(?,?,?,?,?,?,?,?)",
                   (name, board, cat, reg, str(dt.date.today()), lots, amt, price or None))
        st.rerun()

apps = db.query("SELECT * FROM ipo_applications ORDER BY id DESC")
if not apps:
    st.caption("No applications yet. On the IPOs page, pick an IPO and press **I applied for this IPO**, or add one above.")
    st.stop()

# live scores for pending applications
feed, _, _ = ipo.get_feed()
live = {i["key"]: i for i in ipo.with_manual_and_overrides(feed)}

rows = []
for a in apps:
    cur = live.get(ipo.norm(a["name"]))
    if a["status"] == "Pending" and cur and cur.get("meter"):     # keep updating until allotment, then freeze
        a["score_at_allotment"], a["band_at_allotment"] = cur["meter"]["score"], cur["meter"]["band"]
        db.execute("UPDATE ipo_applications SET score_at_allotment=?, band_at_allotment=? WHERE id=?",
                   (a["score_at_allotment"], a["band_at_allotment"], a["id"]))
    gain = None
    if a["listing_open"] and a["issue_price"]:
        gain = (a["listing_open"] / a["issue_price"] - 1) * 100
    profit = (a["listing_open"] - a["issue_price"]) * a["shares_allotted"] if gain is not None and a["shares_allotted"] else None
    rows.append({"ID": a["id"], "IPO": a["name"], "Board": a["board"].upper(), "Category": a["category"],
                 "Lots": a["lots"], "Amount": a["amount"], "Status": a["status"], "Shares": a["shares_allotted"],
                 "Meter said": f"{a['score_at_allotment']:.0f} ({a['band_at_allotment']})" if a["score_at_allotment"] else "–",
                 "Listing gain": gain, "Listing profit": profit, "Registrar": a["registrar"]})
df = pd.DataFrame(rows)

done = df[df.Status != "Pending"]
c = st.columns(4)
c[0].metric("Applications", len(df))
c[1].metric("Allotted", f"{(df.Status == 'Allotted').sum()} of {len(done)}" if len(done) else "–")
c[2].metric("Listing profit (allotted)", inr(df["Listing profit"].sum(), sign=True))
scored = df.dropna(subset=["Listing gain"])
c[3].metric("Avg listing gain", ui.pct(scored["Listing gain"].mean()) if len(scored) else "–")

st.dataframe(ui.styled(df, money=["Amount", "Listing profit"], pcts=["Listing gain"], pnl_cols=["Listing gain", "Listing profit"]),
             hide_index=True, width="stretch")
st.caption("'Meter said' updates while an application is Pending and is frozen once you mark it allotted or not, "
           "so you can compare the meter with what actually happened.")

st.subheader("Update an application")
aid = st.selectbox("Application", df.ID.tolist(), format_func=lambda i: df[df.ID == i].IPO.iloc[0])
a = next(x for x in apps if x["id"] == aid)
if a["registrar"] in ipo.REGISTRARS:
    st.link_button(f"Check allotment on {a['registrar']}", ipo.REGISTRARS[a["registrar"]])
with st.form("upd"):
    c = st.columns(4)
    status = c[0].selectbox("Status", ["Pending", "Allotted", "Not allotted"], index=["Pending", "Allotted", "Not allotted"].index(a["status"]))
    shares = c[1].number_input("Shares allotted", min_value=0, value=int(a["shares_allotted"] or 0))
    iprice = c[2].number_input("Issue price ₹", min_value=0.0, value=float(a["issue_price"] or 0))
    lopen = c[3].number_input("Listing-day open ₹", min_value=0.0, value=float(a["listing_open"] or 0))
    reg = st.selectbox("Registrar", [""] + list(ipo.REGISTRARS),
                       index=([""] + list(ipo.REGISTRARS)).index(a["registrar"]) if a["registrar"] in ipo.REGISTRARS else 0)
    if st.form_submit_button("Save", type="primary"):
        db.execute("UPDATE ipo_applications SET status=?, shares_allotted=?, issue_price=?, listing_open=?, registrar=? WHERE id=?",
                   (status, shares, iprice or None, lopen or None, reg, aid))
        st.rerun()
if st.button("🗑️ Delete this application"):
    db.execute("DELETE FROM ipo_applications WHERE id=?", (aid,))
    st.rerun()
st.caption("Tip: if you keep allotted shares, add them as a BUY at the issue price on the Tradebook page.")
