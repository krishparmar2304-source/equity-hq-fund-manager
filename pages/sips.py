import datetime as dt

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fm import db, mf, ui
from fm.portfolio import xirr
from fm.ui import inr, pct

ui.page_header("SIPs", "Valued with real NAV history (AMFI data via mfapi.in)")


@st.cache_data(ttl=3600, show_spinner="Loading NAV history…")
def navs(code):
    return mf.nav_history(code)


@st.cache_data(ttl=3600, show_spinner=False)
def search(text):
    return mf.search_schemes(text)


tab_list, tab_add, tab_lump = st.tabs(["📋 My SIPs", "➕ Add SIP", "💵 Lump-sum investments"])

# ---------------------------------------------------------------- add
with tab_add:
    q = st.text_input("Search fund name", placeholder="e.g. parag parikh flexi, nippon small cap direct")
    opts = search(q) if q and len(q) >= 3 else []
    if q and not opts:
        st.caption("No funds found (or no internet). Try fewer words.")
    pick = st.selectbox("Choose the exact scheme", opts, format_func=lambda o: o["schemeName"]) if opts else None
    with st.form("add_sip"):
        c = st.columns(4)
        amt = c[0].number_input("Monthly amount ₹", min_value=100.0, step=500.0, value=5000.0)
        day = c[1].number_input("SIP date (day of month)", 1, 28, 5)
        start = c[2].date_input("First instalment month", value=dt.date.today().replace(day=1) - dt.timedelta(days=365), format="DD/MM/YYYY")
        step = c[3].number_input("Yearly step-up %", 0.0, 100.0, 0.0, step=5.0,
                                 help="If your SIP amount goes up every year, e.g. 10%")
        has_end = st.checkbox("This SIP has stopped")
        end = st.date_input("Last instalment date", value=dt.date.today(), format="DD/MM/YYYY") if has_end else None
        if st.form_submit_button("Save SIP", type="primary"):
            if not pick:
                st.error("Search and choose a scheme first.")
            else:
                db.execute("INSERT INTO sips(scheme_code,scheme_name,amount,sip_day,start_date,end_date,stepup_pct) VALUES(?,?,?,?,?,?,?)",
                           (str(pick["schemeCode"]), pick["schemeName"], amt, int(day), str(start), str(end) if end else None, step))
                st.success("SIP saved.")

# ---------------------------------------------------------------- lumpsum
with tab_lump:
    q2 = st.text_input("Search fund name ", key="lq")
    opts2 = search(q2) if q2 and len(q2) >= 3 else []
    pick2 = st.selectbox("Scheme", opts2, format_func=lambda o: o["schemeName"], key="lp") if opts2 else None
    c = st.columns(2)
    ldate = c[0].date_input("Date invested", value=dt.date.today(), format="DD/MM/YYYY", key="ld")
    lamt = c[1].number_input("Amount ₹", min_value=0.0, step=1000.0, key="la")
    if st.button("Save lump sum") and pick2 and lamt > 0:
        db.execute("INSERT INTO mf_lumpsum(scheme_code,scheme_name,date,amount) VALUES(?,?,?,?)",
                   (str(pick2["schemeCode"]), pick2["schemeName"], str(ldate), lamt))
        st.success("Saved.")
    lumps = db.query("SELECT * FROM mf_lumpsum ORDER BY date")
    if lumps:
        rows = []
        for l in lumps:
            _, n = navs(l["scheme_code"])
            v = mf.value_lumpsum(l, n) or {}
            rows.append({"ID": l["id"], "Fund": l["scheme_name"], "Date": l["date"], "Invested": l["amount"],
                         "Value": v.get("value"), "Gain": v.get("gain"), "XIRR": v.get("xirr")})
        ldf = pd.DataFrame(rows)
        st.dataframe(ui.styled(ldf, money=["Invested", "Value", "Gain"], pcts=["XIRR"], pnl_cols=["Gain", "XIRR"]),
                     hide_index=True, width="stretch")
        dl = st.selectbox("Delete a lump sum", [None] + ldf.ID.tolist(), format_func=lambda i: "–" if i is None else f"#{i}")
        if dl and st.button("Delete lump sum"):
            db.execute("DELETE FROM mf_lumpsum WHERE id=?", (dl,))
            st.rerun()

# ---------------------------------------------------------------- list
with tab_list:
    sips = db.query("SELECT * FROM sips ORDER BY start_date")
    if not sips:
        st.info("No SIPs yet. Add one in the **Add SIP** tab, or import a screenshot on the Import page.")
    else:
        summary, details, all_flows = [], {}, []
        for s in sips:
            _, n = navs(s["scheme_code"])
            v = mf.value_sip(s, n)
            details[s["id"]] = (s, v, n)
            nd = mf.next_due(s)
            summary.append({"ID": s["id"], "Fund": s["scheme_name"], "Monthly": s["amount"],
                            "Step-up": f"{s['stepup_pct']:g}%" if s["stepup_pct"] else "–",
                            "Instalments": len(v["instalments"]) if v else 0,
                            "Invested": v["invested"] if v else None, "Value": v["value"] if v else None,
                            "Gain": v["gain"] if v else None, "Gain %": v["gain_pct"] if v else None,
                            "XIRR": v["xirr"] if v else None,
                            "Next due": nd.strftime("%d %b") if nd else "Stopped"})
            if v and len(v["instalments"]):
                all_flows += [(r.nav_date, -r.amount) for r in v["instalments"].itertuples()]
                all_flows.append((v["nav_date"], v["value"]))
        sdf = pd.DataFrame(summary)
        tot_inv, tot_val = sdf.Invested.sum(), sdf.Value.sum()
        c = st.columns(4)
        c[0].metric("Total invested", inr(tot_inv))
        c[1].metric("Current value", inr(tot_val))
        c[2].metric("Gain", inr(tot_val - tot_inv, sign=True), pct((tot_val / tot_inv - 1) * 100 if tot_inv else 0))
        c[3].metric("Overall XIRR", pct(xirr(all_flows)) if all_flows else "–")
        st.dataframe(ui.styled(sdf, money=["Monthly", "Invested", "Value", "Gain"], pcts=["Gain %", "XIRR"],
                               pnl_cols=["Gain", "Gain %", "XIRR"]), hide_index=True, width="stretch")
        st.caption("If a SIP date falls on a holiday, that instalment uses the next day's NAV, like a real SIP. "
                   "Values can differ slightly from your statement because of stamp duty and the exact allotment date.")

        st.subheader("Look at one SIP")
        sid = st.selectbox("SIP", list(details), format_func=lambda i: details[i][0]["scheme_name"])
        s, v, n = details[sid]
        if v and len(v["instalments"]):
            inst = v["instalments"].copy()
            inst["cum_units"] = inst.units.cumsum()
            inst["cum_invested"] = inst.amount.cumsum()
            daily = n[n.index >= pd.Timestamp(inst.nav_date.iloc[0])]
            units = inst.set_index(pd.to_datetime(inst.nav_date)).cum_units.reindex(daily.index, method="ffill")
            invested_line = inst.set_index(pd.to_datetime(inst.nav_date)).cum_invested.reindex(daily.index, method="ffill")
            fig = go.Figure()
            fig.add_trace(go.Scatter(x=daily.index, y=units * daily, name="Value"))
            fig.add_trace(go.Scatter(x=daily.index, y=invested_line, name="Invested", line=dict(dash="dot")))
            fig.update_layout(height=340, margin=dict(l=0, r=0, t=10, b=0), legend=dict(orientation="h"))
            st.plotly_chart(fig, width="stretch")
            st.caption(f"Latest NAV ₹{v['latest_nav']:.4f} on {v['nav_date']:%d %b %Y} · units held {v['units']:.3f}")
            with st.expander("Every instalment"):
                st.dataframe(inst[["due", "nav_date", "nav", "amount", "units"]].rename(columns={
                    "due": "Due date", "nav_date": "NAV date used", "nav": "NAV", "amount": "Amount", "units": "Units"}),
                    hide_index=True, width="stretch")
        else:
            st.caption("No NAV data yet for this SIP (check internet, or the start date is in the future).")
        c = st.columns(2)
        if not s["end_date"] and c[0].button("⏹️ Mark SIP as stopped today"):
            db.execute("UPDATE sips SET end_date=? WHERE id=?", (str(dt.date.today()), sid))
            st.rerun()
        if c[1].button("🗑️ Delete this SIP"):
            db.execute("DELETE FROM sips WHERE id=?", (sid,))
            st.rerun()
