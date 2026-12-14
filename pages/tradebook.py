import datetime as dt

import pandas as pd
import streamlit as st

from fm import db, market, portfolio, ui
from fm.ui import inr

ui.page_header("Tradebook", "Every buy and sell. Profit on a sale is booked against your running average cost.")

tab_add, tab_all, tab_real, tab_div = st.tabs(["➕ Add trade", "📋 All trades", "💰 Realised profit", "🎁 Dividends"])

# ---------------------------------------------------------------- add
with tab_add:
    with st.form("add_txn", clear_on_submit=True):
        c = st.columns(3)
        side = c[0].selectbox("Type", ["BUY", "SELL", "BONUS"],
                              help="BONUS = extra free shares from a bonus issue or a stock split (price 0)")
        symbol = c[1].text_input("NSE symbol", placeholder="e.g. TCS, HDFCBANK, RELIANCE",
                                 help="For a BSE-only stock type its code with .BO, e.g. 543320.BO")
        date = c[2].date_input("Date", value=dt.date.today(), max_value=dt.date.today(), format="DD/MM/YYYY")
        c = st.columns(3)
        qty = c[0].number_input("Quantity", min_value=0.0, step=1.0)
        price = c[1].number_input("Price per share (₹)", min_value=0.0, step=0.05, format="%.2f")
        charges = c[2].number_input("Brokerage + charges (₹)", min_value=0.0, step=1.0, value=0.0,
                                    help="Optional. Delivery charges on most brokers are roughly 0.1–0.15% of the amount.")
        note = st.text_input("Note (optional)", placeholder="Why did you buy/sell?")
        ok = st.form_submit_button("Save trade", type="primary")
    if ok:
        sym = market.clean_symbol(symbol)
        err = None
        if not sym:
            err = "Enter a symbol."
        elif qty <= 0:
            err = "Quantity must be more than 0."
        elif side != "BONUS" and price <= 0:
            err = "Enter the price."
        elif side == "SELL" and portfolio.check_sell(sym, qty, date) + 1e-9 < qty:
            err = f"You only held {portfolio.check_sell(sym, qty, date):g} shares of {sym} on that date."
        elif side == "BUY" and not db.query("SELECT 1 FROM txns WHERE symbol=?", (sym,)):
            with st.spinner(f"Checking {sym} exists…"):
                if not market.symbol_exists(sym):
                    err = (f"Couldn't find a price for **{sym}** on NSE. Check the spelling (use the trading symbol, "
                           "not the company name), or add .BO for a BSE code. If your internet is off, try again later.")
        if err:
            st.error(err)
        else:
            portfolio.add_txn(date, sym, side, qty, 0 if side == "BONUS" else price, charges, note)
            st.cache_data.clear()
            st.success(f"Saved: {side} {qty:g} × {sym} @ {inr(price, 2)}")

# ---------------------------------------------------------------- list
with tab_all:
    df = portfolio.load_txns()
    if df.empty:
        st.info("No trades yet.")
    else:
        syms = st.multiselect("Filter by stock", sorted(df.symbol.unique()))
        v = df[df.symbol.isin(syms)] if syms else df
        v = v.sort_values(["date", "id"], ascending=False).copy()
        v["amount"] = v.qty * v.price
        show = v.rename(columns={"id": "ID", "date": "Date", "symbol": "Stock", "side": "Type", "qty": "Qty",
                                 "price": "Price", "amount": "Amount", "charges": "Charges", "note": "Note"})
        show["Date"] = show["Date"].dt.strftime("%d %b %Y")
        st.dataframe(ui.styled(show[["ID", "Date", "Stock", "Type", "Qty", "Price", "Amount", "Charges", "Note"]],
                               money=["Amount", "Charges"], num=["Qty", "Price"]),
                     hide_index=True, width="stretch")
        st.download_button("⬇️ Download tradebook (CSV)", show.to_csv(index=False).encode(), "tradebook.csv")
        with st.expander("🗑️ Delete a trade (if you made a mistake)"):
            tid = st.selectbox("Trade", v.id.tolist(),
                               format_func=lambda i: (lambda r: f"#{i}: {r.date:%d %b %Y} {r.side} {r.qty:g} {r.symbol} @ {r.price:,.2f}")(v[v.id == i].iloc[0]))
            if st.button("Delete this trade", type="secondary"):
                portfolio.delete_txn(tid)
                st.cache_data.clear()
                st.rerun()

# ---------------------------------------------------------------- realised
with tab_real:
    r = portfolio.realised()
    if r.empty:
        st.info("No sales yet. When you sell, the profit or loss shows here.")
    else:
        r = r.sort_values("date", ascending=False)
        c = st.columns(3)
        c[0].metric("Total realised", inr(r.realised_pnl.sum(), sign=True))
        c[1].metric("Winning sales", f"{(r.realised_pnl > 0).sum()} of {len(r)}")
        to_fy = lambda d: f"FY{(d.year + (1 if d.month > 3 else 0)) % 100:02d}"
        fy = r.date.map(to_fy)
        this_fy = to_fy(dt.date.today())
        c[2].metric(f"This financial year ({this_fy})", inr(r[fy == this_fy].realised_pnl.sum(), sign=True))
        show = pd.DataFrame({"Date": r.date.dt.strftime("%d %b %Y"), "Stock": r.symbol, "Qty": r.qty,
                             "Avg cost": r.avg_cost, "Sell price": r.sell_price, "Charges": r.charges,
                             "Profit": r.realised_pnl, "Return %": r.return_pct, "FY": fy})
        st.dataframe(ui.styled(show, money=["Avg cost", "Sell price", "Charges", "Profit"], pcts=["Return %"],
                               pnl_cols=["Profit", "Return %"], num=["Qty"]),
                     hide_index=True, width="stretch")
        st.caption("Financial year runs April to March. For tax you also need holding period (short vs long term) "
                   "per lot; this page uses average cost, so ask your CA / use your broker's tax P&L for filing.")
        by_fy = show.groupby("FY")["Profit"].sum().reset_index()
        st.bar_chart(by_fy, x="FY", y="Profit")

# ---------------------------------------------------------------- dividends
with tab_div:
    with st.form("add_div", clear_on_submit=True):
        c = st.columns(3)
        dsym = c[0].text_input("Stock symbol")
        ddate = c[1].date_input("Date received", value=dt.date.today(), format="DD/MM/YYYY")
        damt = c[2].number_input("Total amount received (₹)", min_value=0.0, step=1.0)
        if st.form_submit_button("Save dividend"):
            if dsym and damt > 0:
                db.execute("INSERT INTO dividends(date,symbol,amount) VALUES(?,?,?)",
                           (str(ddate), market.clean_symbol(dsym), damt))
                st.cache_data.clear()
                st.success("Saved.")
            else:
                st.error("Enter the symbol and amount.")
    d = portfolio.dividends()
    if not d.empty:
        st.metric("Total dividends", inr(d.amount.sum()))
        st.dataframe(ui.styled(d[["date", "symbol", "amount"]].rename(columns={"date": "Date", "symbol": "Stock", "amount": "Amount"}),
                               money=["Amount"]), hide_index=True, width="stretch")
        did = st.selectbox("Delete dividend", [None] + d.id.tolist(),
                           format_func=lambda i: "–" if i is None else f"#{i}")
        if did and st.button("Delete"):
            db.execute("DELETE FROM dividends WHERE id=?", (did,))
            st.rerun()
