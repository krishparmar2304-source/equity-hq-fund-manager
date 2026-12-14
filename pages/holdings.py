"""Holdings (project report, Figure 3.5): positions at average cost with live prices, day and
overall P&L, sector, size and results-date tags."""
import datetime as dt

import pandas as pd
import plotly.express as px
import streamlit as st

from fm import cached, ui
from fm.ui import esc, inr, pct


def _refresh():
    cached.refresh_prices()


# ---------------------------------------------------------------- header + toolbar
head = st.columns([5, 1.05, 0.85, 0.85], vertical_alignment="center")
with head[0]:
    ui.page_header("Holdings", "Your long-term portfolio. Prices are live (Yahoo, ~15 min delayed).")
head[1].button("Refresh", icon=":material/refresh:", on_click=_refresh, width="stretch")
auto_on = head[2].checkbox("Auto", key="auto_hold_on")
every = head[3].selectbox("Every", ["5m", "15m", "30m"], index=1, key="auto_hold_every",
                          label_visibility="collapsed", disabled=not auto_on)
st.html(f'<div style="text-align:right;color:{ui.MUTED};font-size:.82rem;margin-top:-8px">'
        f'<span class="fm-dot"></span>Last refreshed {ui.ago(cached.holdings_time())}</div>')
ui.auto_refresh(ui.AUTO_CHOICES[every] if auto_on else 0, _refresh)

h = cached.holdings()
if h.empty:
    st.info("You don't hold any stocks yet. Add a buy on the **Tradebook** page.")
    st.stop()

# ---------------------------------------------------------------- summary cards
inv, val, pnl, day = h.invested.sum(), h.value.sum(), h.pnl.sum(), h.day_pnl.sum()
prev = val - day
st.html(ui.kpi_grid([
    ui.kpi("Invested", inr(inv)),
    ui.kpi("Current value", inr(val)),
    ui.kpi("Overall P&L", inr(pnl, sign=True), pct(pnl / inv * 100 if inv else 0), value_color=ui.pnl_color(pnl),
           sub_color=ui.pnl_color(pnl)),
    ui.kpi("Day P&L", inr(day, sign=True), pct(day / prev * 100 if prev else 0), value_color=ui.pnl_color(day),
           sub_color=ui.pnl_color(day)),
], columns=4))

# ---------------------------------------------------------------- positions table
today = dt.date.today()


def results_tag(d):
    if not d:
        return ""
    d = pd.Timestamp(d).date()
    if 0 <= (d - today).days <= 30:
        return ui.chip(f"Results {d.day} {d:%b}", "res")
    return ""


SORTS = {"Current value": ("value", False), "Overall P&L %": ("pnl_pct", False), "Day P&L": ("day_pnl", False),
         "Invested": ("invested", False), "Stock (A–Z)": ("symbol", True)}

with st.container(border=True, key="card_positions"):
    bar = st.columns([4, 1.1, 1.2], vertical_alignment="center")
    bar[0].html(f'<div class="fm-h">Positions <span style="color:{ui.MUTED};font-weight:400">· {len(h)}</span></div>')
    with bar[1].popover("Filter & sort", icon=":material/tune:", width="stretch"):
        sort_by = st.selectbox("Sort by", list(SORTS), key="hold_sort")
        sectors = st.multiselect("Sector", sorted(h.sector.dropna().unique()), key="hold_sectors")
        sizes = st.pills("Size", ["Large", "Mid", "Small", "Unknown"], selection_mode="multi", key="hold_sizes")
    if bar[2].button("Add stocks", icon=":material/add:", width="stretch"):
        st.switch_page("pages/tradebook.py")

    view = h.copy()
    if sectors:
        view = view[view.sector.isin(sectors)]
    if sizes:
        view = view[view.cap_class.isin(sizes)]
    col, asc = SORTS[sort_by]
    view = view.sort_values(col, ascending=asc)

    def pnl_cell(amount, p):
        c = ui.pnl_color(amount)
        return f'<td style="color:{c}">{inr(amount, sign=True)}<div class="small">{pct(p)}</div></td>'

    rows = []
    for r in view.itertuples():
        day_pct = r.day_change_pct if pd.notna(r.day_change_pct) else 0.0
        size = f"{r.cap_class} cap" if r.cap_class and r.cap_class != "Unknown" else "–"
        rows.append(
            f'<tr><td class="l"><span class="sym">{esc(r.symbol)}</span>{results_tag(r.results_date)}'
            f'<div class="co">{esc(r.name)}</div></td>'
            f'<td>{inr(r.avg_cost)}</td><td>{r.qty:g}</td><td>{inr(r.invested)}</td><td>{inr(r.price)}</td>'
            f'{pnl_cell(r.day_pnl, day_pct)}{pnl_cell(r.pnl, r.pnl_pct)}'
            f'<td>{inr(r.value)}</td><td class="l muted">{esc(r.sector)}</td><td class="l muted">{size}</td></tr>')
    st.html('<table class="fm-table"><thead><tr><th class="l">Stock</th><th>Avg</th><th>Qty</th><th>Invested</th>'
            '<th>LTP</th><th>Day P&amp;L</th><th>Overall P&amp;L</th><th>Cur. Value</th><th class="l">Sector</th>'
            '<th class="l">Cap</th></tr></thead><tbody>' + "".join(rows) + "</tbody></table>")

st.caption("Results dates are estimates from Yahoo Finance; check the company's stock-exchange filing to be sure. "
           "Large/Mid/Small use approximate SEBI cut-offs (about ₹1 lakh crore and ₹33,000 crore).")

# ---------------------------------------------------------------- P&L chart + download
with st.container(border=True, key="card_pnlchart"):
    st.html('<div class="fm-h">P&amp;L by stock</div>')
    pv = view.sort_values("pnl")
    fig = px.bar(pv, x="pnl", y="symbol", orientation="h", labels={"pnl": "P&L ₹", "symbol": ""})
    fig.update_traces(marker_color=[ui.GREEN if v >= 0 else ui.RED for v in pv.pnl],
                      hovertemplate="%{y}: ₹%{x:,.0f}<extra></extra>")
    fig.update_layout(height=max(250, 30 * len(pv)), margin=dict(l=0, r=0, t=10, b=0))
    st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})

out = pd.DataFrame({
    "Stock": view.symbol, "Company": view.name, "Qty": view.qty, "Avg cost": view.avg_cost, "Price": view.price,
    "Today %": view.day_change_pct, "Invested": view.invested, "Value": view.value, "P&L": view.pnl,
    "P&L %": view.pnl_pct, "Day P&L": view.day_pnl, "Weight %": view.weight_pct, "Sector": view.sector,
    "Size": view.cap_class, "Next results": view.results_date,
})
st.download_button("Download holdings (CSV)", out.to_csv(index=False).encode(), "holdings.csv", "text/csv",
                   icon=":material/download:")
