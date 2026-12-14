import datetime as dt
import io
import os
import shutil
import sqlite3

import pandas as pd
import streamlit as st

from fm import ai, db, ui

ui.page_header("Settings & Backup")

st.subheader("🤖 AI (Google Gemini)")
st.markdown("Needed for **Stock Analysis** and **screenshot import**. It's free:\n"
            "1. Open [aistudio.google.com/apikey](https://aistudio.google.com/apikey) and sign in with Google.\n"
            "2. Click **Create API key**, copy it.\n3. Paste it below and press Save.")
cur = db.get_setting("gemini_api_key", "")
key = st.text_input("Gemini API key", value=cur, type="password")
model = st.text_input("Model (leave as is unless it stops working)", value=db.get_setting("gemini_model", "gemini-flash-latest"))
c = st.columns(3)
if c[0].button("Save", type="primary"):
    db.set_setting("gemini_api_key", key.strip())
    db.set_setting("gemini_model", model.strip())
    st.success("Saved.")
if c[1].button("Test the key"):
    try:
        st.success("Works! AI said: " + ai.chat([{"role": "user", "content": "Reply with just: OK"}], "Be brief.")[:60])
    except ai.AIError as e:
        st.error(str(e))
st.caption("Your key is stored only on this computer, in the app's database file.")

st.divider()
st.subheader("💾 Backup")
st.write("Everything you've entered is in one file. Download a copy now and then (e.g. to Google Drive).")
if os.path.exists(db.DB_PATH):
    buf = io.BytesIO()
    src = sqlite3.connect(db.DB_PATH)
    tmp = db.DB_PATH + ".bak"
    dst = sqlite3.connect(tmp)
    src.backup(dst)
    dst.close()
    src.close()
    with open(tmp, "rb") as f:
        data = f.read()
    os.remove(tmp)
    st.download_button("⬇️ Download backup (.db)", data, f"fund_manager_backup_{dt.date.today()}.db")

    xbuf = io.BytesIO()
    with pd.ExcelWriter(xbuf, engine="openpyxl") as xw:
        for t, name in (("txns", "Trades"), ("dividends", "Dividends"), ("sips", "SIPs"), ("mf_lumpsum", "Lump sums"),
                        ("watchlist", "Watchlist"), ("ipo_applications", "IPO applications")):
            pd.DataFrame(db.query(f"SELECT * FROM {t}")).to_excel(xw, sheet_name=name, index=False)
    st.download_button("⬇️ Export everything to Excel", xbuf.getvalue(), f"fund_manager_{dt.date.today()}.xlsx")

up = st.file_uploader("Restore from a backup (.db) — replaces ALL current data", type=["db"])
if up and st.button("Restore this backup", type="secondary"):
    head = up.getvalue()[:16]
    if not head.startswith(b"SQLite format 3"):
        st.error("That isn't a backup file from this app.")
    else:
        if os.path.exists(db.DB_PATH):
            shutil.copy(db.DB_PATH, db.DB_PATH + f".before_restore_{dt.datetime.now():%Y%m%d%H%M}")
        for ext in ("-wal", "-shm"):
            if os.path.exists(db.DB_PATH + ext):
                os.remove(db.DB_PATH + ext)
        with open(db.DB_PATH, "wb") as f:
            f.write(up.getvalue())
        db.init_db()
        st.cache_data.clear()
        st.success("Restored. Your previous data was kept as a copy in the data folder.")

st.divider()
st.subheader("🧹 Refresh cached data")
if st.button("Clear cached prices, company info and NAVs"):
    db.execute("DELETE FROM symbol_meta")
    db.execute("DELETE FROM nav_cache")
    db.execute("DELETE FROM ipo_cache")
    st.cache_data.clear()
    st.success("Cleared. Data will be downloaded again.")

st.divider()
st.caption("Equity HQ · Fund Manager. Data: Yahoo Finance (prices, company info), mfapi.in / AMFI (fund NAVs), "
           "Google News (headlines), NSE and ipowatch.in (IPOs, unofficial GMP), Google Gemini (AI). "
           "For personal tracking and learning only; not investment advice.")
