import datetime as dt
import json

import pandas as pd
import streamlit as st

from fm import ai, cached, db, market, news, ui
from fm.ui import inr

ui.page_header("Stock Analysis", "Chat with an AI that thinks like a long-term fund manager. It explains; it doesn't decide for you.")

if not ai.api_key() and not ai.DEMO:
    st.warning("Add your free Gemini API key on the **Settings** page to use this.")
    st.page_link("pages/settings.py", label="Open Settings", icon="⚙️")

h = cached.holdings()
held = h.symbol.tolist() if not h.empty else []
c = st.columns([2, 2])
choice = c[0].selectbox("Pick a stock you hold", ["—"] + held)
typed = c[1].text_input("…or type any NSE symbol", placeholder="e.g. TITAN")
symbol = market.clean_symbol(typed) if typed else (choice if choice != "—" else None)
if not symbol:
    st.stop()


def pctv(x):
    return f"{x * 100:.1f}%" if isinstance(x, (int, float)) else "n/a"


@st.cache_data(ttl=3600, show_spinner="Collecting company data…")
def build_context(symbol, position_text):
    info = market.get_info(symbol)
    hist = market.get_history([symbol], dt.date.today() - dt.timedelta(days=5 * 365))
    lines = [f"Company: {info.get('longName', symbol)} (NSE: {symbol})",
             f"Sector / industry: {info.get('sector', 'n/a')} / {info.get('industry', 'n/a')}"]
    if info.get("marketCap"):
        lines.append(f"Market cap: ₹{info['marketCap'] / 1e7:,.0f} crore ({market.cap_class(info['marketCap'])} cap)")
    f = [("P/E (trailing)", info.get("trailingPE")), ("P/E (forward)", info.get("forwardPE")),
         ("Price/Book", info.get("priceToBook")), ("Debt/Equity (%)", info.get("debtToEquity")),
         ("Dividend yield (%)", info.get("dividendYield"))]
    lines.append("Valuation: " + ", ".join(f"{k} {v:.2f}" for k, v in f if isinstance(v, (int, float))))
    lines.append(f"Return on equity {pctv(info.get('returnOnEquity'))}, profit margin {pctv(info.get('profitMargins'))}, "
                 f"operating margin {pctv(info.get('operatingMargins'))}, revenue growth (yoy) {pctv(info.get('revenueGrowth'))}, "
                 f"earnings growth (yoy) {pctv(info.get('earningsGrowth'))}")
    if info.get("recommendationKey"):
        lines.append(f"Analyst consensus: {info.get('recommendationKey')} from {info.get('numberOfAnalystOpinions', '?')} analysts, "
                     f"mean target ₹{info.get('targetMeanPrice', 'n/a')}")
    if not hist.empty and symbol in hist:
        s = hist[symbol].dropna()
        p = s.iloc[-1]
        perf = []
        for label, days in (("1 month", 21), ("6 months", 126), ("1 year", 252), ("3 years", 756), ("5 years", 1250)):
            if len(s) > days:
                perf.append(f"{label} {(p / s.iloc[-days - 1] - 1) * 100:+.1f}%")
        lines.append(f"Price ₹{p:,.2f}. Returns: " + ", ".join(perf))
        y = s.tail(252)
        lines.append(f"52-week range ₹{y.min():,.2f} – ₹{y.max():,.2f}; price is {(p / y.max() - 1) * 100:.1f}% from the high. "
                     f"200-day average ₹{s.tail(200).mean():,.2f}.")
    if info.get("longBusinessSummary"):
        lines.append("Business: " + info["longBusinessSummary"][:1200])
    heads = news.headlines([symbol], days=30).head(8)
    if not heads.empty:
        lines.append("Recent headlines: " + " | ".join(heads.title.tolist()))
    lines.append(position_text)
    return "\n".join(lines)


pos = "The investor does not hold this stock."
if symbol in held:
    r = h[h.symbol == symbol].iloc[0]
    pos = (f"The investor holds {r.qty:g} shares at average cost ₹{r.avg_cost:,.2f} (invested ₹{r.invested:,.0f}), "
           f"now worth ₹{r.value:,.0f} ({r.pnl_pct:+.1f}%), {r.weight_pct:.1f}% of their portfolio, first bought "
           f"{pd.Timestamp(r.first_buy):%b %Y}.")

context = build_context(symbol, pos)
with st.expander("Data the AI will see"):
    st.text(context)

SYSTEM = (
    "You are an experienced Indian long-term equity fund manager speaking to a retail investor. "
    "Use the company data provided (it may be incomplete or slightly out of date; say so when it matters). "
    "Think about business quality, growth, valuation versus history and peers, balance sheet, management/governance red flags, "
    "and the investor's own position size and cost. Be balanced: give the bull case and the bear case. "
    "Use plain English, short sections and bullet points, rupee amounts in Indian style. "
    "Do not invent numbers that are not in the data; if you use general knowledge, say it is general knowledge. "
    "Never tell them with certainty to buy or sell; end with what to watch and that this is not financial advice."
    "\n\nCOMPANY DATA:\n" + context
)

# ---------------------------------------------------------------- chat
key = f"chat_{symbol}"
if key not in st.session_state:
    st.session_state[key] = []
msgs = st.session_state[key]

if not msgs:
    st.write("Try one of these:")
    starters = ["Give me a full fund-manager review of this stock.",
                "Is the valuation reasonable compared to its growth?",
                "Should I add more, hold, or trim my position? What would make you change your mind?",
                "What are the biggest risks?"]
    cols = st.columns(len(starters))
    for i, sq in enumerate(starters):
        if cols[i].button(sq, key=f"st{i}", width="stretch"):
            msgs.append({"role": "user", "content": sq})
            st.rerun()

for m in msgs:
    with st.chat_message(m["role"]):
        st.markdown(m["content"])

if msgs and msgs[-1]["role"] == "user":
    with st.chat_message("assistant"):
        with st.spinner("Thinking…"):
            try:
                ans = ai.chat(msgs, SYSTEM)
            except ai.AIError as e:
                ans = None
                st.error(str(e))
        if ans:
            st.markdown(ans)
            msgs.append({"role": "assistant", "content": ans})

if q := st.chat_input(f"Ask about {symbol}…"):
    msgs.append({"role": "user", "content": q})
    st.rerun()

c = st.columns(3)
if msgs and c[0].button("💾 Save this chat"):
    db.execute("INSERT INTO analysis_chats(symbol,created_at,messages) VALUES(?,?,?)",
               (symbol, dt.datetime.now().isoformat(timespec="minutes"), json.dumps(msgs)))
    st.success("Saved.")
if msgs and c[1].button("🧹 New chat"):
    st.session_state[key] = []
    st.rerun()

saved = db.query("SELECT * FROM analysis_chats WHERE symbol=? ORDER BY id DESC", (symbol,))
if saved:
    st.subheader("Saved chats")
    for sc in saved:
        with st.expander(f"{sc['created_at'].replace('T', ' ')}"):
            for m in json.loads(sc["messages"]):
                st.markdown(f"**{'You' if m['role'] == 'user' else 'AI'}:** {m['content']}")
            if st.button("Delete", key=f"del{sc['id']}"):
                db.execute("DELETE FROM analysis_chats WHERE id=?", (sc["id"],))
                st.rerun()
