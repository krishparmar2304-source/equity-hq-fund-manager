import datetime as dt

import pandas as pd
import streamlit as st

from fm import ai, db, market, mf, portfolio, ui

ui.page_header("Importfolio", "Bring in your existing portfolio without typing every trade")

tab_shot, tab_csv = st.tabs(["📸 From a screenshot (AI)", "📄 From a CSV file"])

with tab_shot:
    st.write("Take a screenshot of your **holdings** (Zerodha, Groww, Upstox, Angel…) or your **SIP list**. "
             "The AI reads it, then **you check every row** before anything is saved.")
    kind = st.radio("What's in the screenshot?", ["Stocks holdings", "Mutual fund SIPs"], horizontal=True)
    up = st.file_uploader("Screenshot (PNG / JPG)", type=["png", "jpg", "jpeg", "webp"])
    if up and st.button("Read screenshot", type="primary"):
        with st.spinner("AI is reading the screenshot…"):
            try:
                rows = ai.read_screenshot(up.getvalue(), up.type or "image/png",
                                          "stocks" if kind.startswith("Stocks") else "sips")
                st.session_state["import_rows"] = (kind, rows)
            except ai.AIError as e:
                st.error(str(e))

    if "import_rows" in st.session_state:
        k, rows = st.session_state["import_rows"]
        if k.startswith("Stocks"):
            st.subheader("Check and fix the rows")
            df = pd.DataFrame(rows, columns=["symbol", "qty", "avg_price"])
            df["include"] = True
            edited = st.data_editor(df, num_rows="dynamic", width="stretch", column_config={
                "symbol": st.column_config.TextColumn("NSE symbol"),
                "qty": st.column_config.NumberColumn("Quantity", min_value=0),
                "avg_price": st.column_config.NumberColumn("Average price ₹", min_value=0, format="%.2f"),
                "include": st.column_config.CheckboxColumn("Save?"),
            })
            bdate = st.date_input("Buy date to record (screenshots don't show it; use your first purchase date if you know it)",
                                  value=dt.date.today(), format="DD/MM/YYYY")
            if st.button("Save these holdings as buys", type="primary"):
                n = 0
                for _, r in edited.iterrows():
                    if r.get("include") and r.get("symbol") and (r.get("qty") or 0) > 0 and (r.get("avg_price") or 0) > 0:
                        portfolio.add_txn(bdate, r.symbol, "BUY", r.qty, r.avg_price, 0, "imported from screenshot")
                        n += 1
                st.cache_data.clear()
                del st.session_state["import_rows"]
                st.success(f"Saved {n} holdings. See them on the Holdings page.")
        else:
            st.subheader("Match each fund, then save as a SIP")
            st.caption("Pick the exact scheme for each row (Direct/Regular and Growth/IDCW matter).")
            for i, r in enumerate(rows):
                with st.container(border=True):
                    st.markdown(f"**{r.get('fund_name')}**")
                    opts = mf.search_schemes((r.get("fund_name") or "")[:40])
                    c = st.columns([3, 1, 1, 1])
                    pick = c[0].selectbox("Scheme", opts, key=f"s{i}", format_func=lambda o: o["schemeName"]) if opts else None
                    amt = c[1].number_input("Monthly ₹", value=float(r.get("amount") or 0), key=f"a{i}")
                    day = c[2].number_input("SIP day", 1, 28, int(r.get("sip_day") or 5), key=f"d{i}")
                    start = c[3].date_input("Started", value=dt.date.today() - dt.timedelta(days=365), key=f"t{i}", format="DD/MM/YYYY")
                    if pick and st.button("Save this SIP", key=f"b{i}"):
                        db.execute("INSERT INTO sips(scheme_code,scheme_name,amount,sip_day,start_date) VALUES(?,?,?,?,?)",
                                   (str(pick["schemeCode"]), pick["schemeName"], amt, day, str(start)))
                        st.success("Saved.")
                    if not opts:
                        st.caption("No match found automatically. Add it on the SIPs page by searching a shorter name.")

with tab_csv:
    st.write("Supported: **Zerodha Console tradebook** (Reports → Tradebook → download CSV) or the simple template below.")
    tmpl = pd.DataFrame([{"date": "2025-05-04", "symbol": "TCS", "side": "BUY", "qty": 5, "price": 3450.5, "charges": 20},
                         {"date": "2025-08-10", "symbol": "TCS", "side": "SELL", "qty": 2, "price": 3600, "charges": 15}])
    st.download_button("⬇️ Download blank template", tmpl.to_csv(index=False).encode(), "trades_template.csv")
    f = st.file_uploader("CSV file", type=["csv"])
    if f:
        try:
            raw = pd.read_csv(f)
        except Exception as e:
            st.error(f"Couldn't read that file: {e}")
            st.stop()
        cols = {c.lower().strip(): c for c in raw.columns}
        if {"trade_date", "trade_type", "quantity", "price", "symbol"} <= set(cols):   # Zerodha
            df = pd.DataFrame({
                "date": pd.to_datetime(raw[cols["trade_date"]]).dt.date,
                "symbol": raw[cols["symbol"]].astype(str).str.upper().str.replace("-EQ", "", regex=False),
                "side": raw[cols["trade_type"]].astype(str).str.upper(),
                "qty": raw[cols["quantity"]].astype(float), "price": raw[cols["price"]].astype(float), "charges": 0.0,
            })
            if "segment" in cols:
                df = df[raw[cols["segment"]].astype(str).str.upper().isin(["EQ", "EQUITY"]).values]
            # one row per order instead of per partial fill
            df["amt"] = df.qty * df.price
            df = df.groupby(["date", "symbol", "side"], as_index=False).agg(qty=("qty", "sum"), amt=("amt", "sum"), charges=("charges", "sum"))
            df["price"] = df.amt / df.qty
            df = df.drop(columns="amt")
            st.caption("Detected Zerodha tradebook format.")
        elif {"date", "symbol", "side", "qty", "price"} <= set(cols):
            df = pd.DataFrame({"date": pd.to_datetime(raw[cols["date"]], dayfirst=False).dt.date,
                               "symbol": raw[cols["symbol"]].astype(str).str.upper().str.strip(),
                               "side": raw[cols["side"]].astype(str).str.upper().str.strip(),
                               "qty": raw[cols["qty"]].astype(float), "price": raw[cols["price"]].astype(float),
                               "charges": raw[cols["charges"]].fillna(0).astype(float) if "charges" in cols else 0.0})
        else:
            st.error("Columns not recognised. Use the template (date, symbol, side, qty, price, charges).")
            st.stop()
        df = df[df.side.isin(["BUY", "SELL", "BONUS"])].sort_values("date")
        existing = portfolio.load_txns()
        if not existing.empty:
            key = lambda d: d.date.astype(str) + d.symbol + d.side + d.qty.round(4).astype(str)
            ex = existing.assign(date=existing.date.dt.date)
            df["already saved"] = key(df.assign(date=df.date.astype(str))).isin(set(key(ex.assign(date=ex.date.astype(str)))))
        else:
            df["already saved"] = False
        st.dataframe(df, hide_index=True, width="stretch")
        new = df[~df["already saved"]]
        st.write(f"**{len(new)}** new trades to import ({len(df) - len(new)} already in your tradebook will be skipped).")
        if len(new) and st.button("Import trades", type="primary"):
            for _, r in new.iterrows():
                portfolio.add_txn(r.date, r.symbol, r.side, r.qty, r.price, r.charges, "imported from CSV")
            st.cache_data.clear()
            st.success(f"Imported {len(new)} trades.")
