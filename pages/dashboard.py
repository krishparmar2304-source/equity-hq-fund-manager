"""Dashboard (project report, Figure 3.4): value and P&L, the portfolio against the NIFTY 500 on
matched cash flows, sector and market-cap mix, top gainers and losers."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from fm import cached, notify, portfolio, ui
from fm.ui import esc, inr, pct

h = cached.holdings()
txns = portfolio.load_txns()


def _toggle_hide():
    st.session_state["hide_values"] = not st.session_state.get("hide_values", False)


def _refresh():
    cached.refresh_prices()
    cached.value_history.clear()
    cached.benchmark_xirr.clear()


# ---------------------------------------------------------------- header + toolbar
head = st.columns([3.6, 1.25, 1.3, 0.5, 2, 0.75], vertical_alignment="center")
with head[0]:
    ui.page_header("Dashboard", status=f"Last refreshed {ui.ago(cached.holdings_time())}")
head[1].button("Refresh", icon=":material/refresh:", on_click=_refresh, width="stretch")
auto = head[2].selectbox("Auto refresh", list(ui.AUTO_CHOICES), format_func=lambda k: f"Auto: {k}",
                         key="auto_dash", label_visibility="collapsed")
head[3].button("", icon=":material/visibility_off:" if ui.hidden() else ":material/visibility:",
               help="Hide or show amounts", on_click=_toggle_hide, key="eye_dash")
if head[4].button("Add transaction", icon=":material/add:", type="primary", width="stretch"):
    st.switch_page("pages/tradebook.py")
n_notes = len(notify.items(h))
head[5].page_link("pages/notifications.py", label=str(n_notes) if n_notes else "Alerts",
                  icon=":material/notifications:", help="Notifications")
ui.auto_refresh(ui.AUTO_CHOICES[auto], _refresh)

if h.empty and txns.empty:
    st.info("No stocks yet. Add your first buy on the **Tradebook** page, or import a screenshot / CSV on the **Importfolio** page.")
    st.page_link("pages/tradebook.py", label="Go to Tradebook", icon=":material/receipt_long:")
    st.page_link("pages/import_data.py", label="Go to Importfolio", icon=":material/download:")
    st.stop()

# ---------------------------------------------------------------- headline cards
value = h["value"].sum() if not h.empty else 0.0
invested = h["invested"].sum() if not h.empty else 0.0
unreal = value - invested
unreal_pct = unreal / invested * 100 if invested else 0.0
real = portfolio.realised()
real_total = real["realised_pnl"].sum() if not real.empty else 0.0
divs = portfolio.dividends()
div_total = divs["amount"].sum() if not divs.empty else 0.0
priced = int(h["prev_close"].notna().sum()) if not h.empty and "prev_close" in h else 0
arrow = "▲" if unreal >= 0 else "▼"

hero = ui.kpi("Current value", inr(value), hero=True, sub="UNREALIZED", style="height:100%;box-sizing:border-box",
              delta=f"{arrow} {inr(abs(unreal))} ({pct(unreal_pct)})")
st.html(ui.kpi_grid([
    f'<div style="grid-row:span 2">{hero}</div>',
    ui.kpi("Invested", inr(invested)),
    ui.kpi("Unrealized P&L", inr(unreal, sign=True), pct(unreal_pct), value_color=ui.pnl_color(unreal)),
    ui.kpi("Realized P&L", inr(real_total + div_total, sign=True), "incl. dividends" if div_total else None,
           value_color=ui.pnl_color(real_total + div_total)),
    ui.kpi("Positions", str(len(h)), "all priced" if priced == len(h) else f"{priced} of {len(h)} priced"),
], columns=3))

# ---------------------------------------------------------------- portfolio vs index
with st.container(border=True, key="card_chart"):
    benchmark = st.session_state.get("benchmark", "NIFTY 500")
    bname = benchmark.title()
    hist, _ = cached.value_history(benchmark)
    since = txns.date.min()
    top = st.columns([4, 1.4], vertical_alignment="top")
    title = (f'<div class="fm-h">Portfolio vs {esc(bname)}</div>'
             f'<div class="fm-sub" style="font-size:.85rem">money-weighted · since {since.day} {since:%b %Y}</div>')
    if hist.empty:
        top[0].html(title)
        st.caption("Price history not available right now (check your internet connection).")
    else:
        last = hist.iloc[-1]
        you, net, idx = float(last.iloc[0]), float(last.iloc[1]), float(last.iloc[2])
        you_pct = (you / net - 1) * 100 if net else 0.0
        idx_pct = (idx / net - 1) * 100 if net else 0.0
        diff = you_pct - idx_pct
        top[0].html(
            title + f'<div style="margin-top:14px;font-size:.9rem">'
            f'<span style="color:{ui.TEXT};font-weight:600">— Your portfolio</span> '
            f'<span style="color:{ui.pnl_color(you_pct)}">{pct(you_pct)}</span>'
            f'<span style="color:{ui.MUTED};margin-left:22px">— {esc(bname)}</span> '
            f'<span style="color:{ui.pnl_color(idx_pct)}">{pct(idx_pct)}</span></div>')
        with top[1]:
            st.html(f'<div style="text-align:right"><span class="fm-pill {"good" if diff >= 0 else "bad"}">'
                    f'{"Beating" if diff >= 0 else "Behind"} by {abs(diff):.2f}%</span></div>')
            st.selectbox("Compare with", ["NIFTY 500", "NIFTY 50", "SENSEX"], key="benchmark",
                         label_visibility="collapsed")

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=hist.index, y=hist.iloc[:, 2], name=bname, mode="lines",
                                 line=dict(color="#8d959e", width=1.6), fill="tozeroy",
                                 fillcolor="rgba(150,160,170,0.10)"))
        fig.add_trace(go.Scatter(x=hist.index, y=hist.iloc[:, 0], name="Your portfolio", mode="lines",
                                 line=dict(color="#ffffff", width=2.4), fill="tonexty",
                                 fillcolor="rgba(255,255,255,0.06)"))
        fig.update_layout(height=330, margin=dict(l=0, r=0, t=6, b=0), showlegend=False, hovermode="x unified",
                          xaxis=dict(visible=False), yaxis=dict(visible=False),
                          paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                          hoverlabel=dict(bgcolor="#1b2530", font_color=ui.TEXT))
        fig.update_traces(hovertemplate="₹%{y:,.0f}")
        st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})

        my_xirr = portfolio.xirr(portfolio.portfolio_cashflows(
            txns, value, divs.assign(date=pd.to_datetime(divs["date"])) if not divs.empty else None))
        idx_xirr = cached.benchmark_xirr(benchmark)
        gap = you - idx
        xirr_txt = (f'&nbsp; · XIRR: you {pct(my_xirr)}, {esc(bname)} {pct(idx_xirr)}'
                    if my_xirr is not None and idx_xirr is not None else "")
        st.html(
            f'<div style="color:{ui.MUTED};font-size:.88rem">On <span style="color:{ui.TEXT}">{inr(net)}</span> invested:'
            f'&nbsp;&nbsp; you hold <span style="color:{ui.TEXT}">{inr(you)}</span>'
            f'&nbsp; · {esc(bname)} would be <span style="color:{ui.TEXT}">{inr(idx)}</span>'
            f'&nbsp; <span style="color:{ui.pnl_color(gap)}">({inr(gap, sign=True)} · '
            f'{pct((you / idx - 1) * 100 if idx else 0)})</span>{xirr_txt}</div>')

# ---------------------------------------------------------------- sector + market cap
if not h.empty:
    left, right = st.columns(2)
    with left, st.container(border=True, key="card_sector", height="stretch"):
        st.html('<div class="fm-h"><span style="color:#7fb2dc">◔</span>&nbsp; By Sector</div>')
        sec = h.groupby("sector", as_index=False)["value"].sum().sort_values("value", ascending=False)
        sec["pct"] = sec["value"] / sec["value"].sum() * 100
        colors = [ui.SERIES[i % len(ui.SERIES)] for i in range(len(sec))]
        a, b = st.columns([1, 1.7], vertical_alignment="center")
        with a:
            fig = go.Figure(go.Pie(labels=sec.sector, values=sec.value, hole=0.66, sort=False,
                                   marker=dict(colors=colors, line=dict(color=ui.CARD, width=2)),
                                   textinfo="none", hovertemplate="%{label}: %{percent}<extra></extra>"))
            fig.update_layout(height=200, margin=dict(l=0, r=0, t=0, b=0), showlegend=False,
                              paper_bgcolor="rgba(0,0,0,0)",
                              annotations=[dict(text=f'<span style="font-size:12px;color:{ui.MUTED}">Total</span><br>'
                                                     f'<b style="font-size:16px">100%</b>', showarrow=False,
                                                font=dict(color=ui.TEXT))])
            st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})
        b.html('<div class="fm-legend">' + "".join(
            f'<div class="row"><span><span class="fm-sw" style="background:{c}"></span>{esc(s)}</span>'
            f'<span>{p:.1f}%</span></div>' for s, p, c in zip(sec.sector, sec.pct, colors)) + "</div>")

    with right, st.container(border=True, key="card_cap", height="stretch"):
        cap = h.groupby("cap_class")["value"].sum()
        order = [c for c in ("Large", "Mid", "Small", "Unknown") if c in cap.index]
        tot = cap.sum()
        shares = {c: cap[c] / tot * 100 for c in order}
        bar = "".join(f'<div style="width:{shares[c]:.2f}%;background:{ui.CAP_COLOR[c]}"></div>' for c in order)
        legend = "&nbsp;&nbsp;&nbsp;".join(
            f'<span style="color:{ui.MUTED};font-size:.88rem"><span class="fm-sw" style="background:{ui.CAP_COLOR[c]};'
            f'width:8px;height:8px;margin-right:6px"></span>{c} cap {shares[c]:.0f}%</span>' for c in order)
        rows = "".join(f'<div class="row"><span>{c} cap</span><span>{shares[c]:.1f}%</span></div>' for c in order)
        st.html('<div class="fm-h"><span style="color:#7fb2dc">◫</span>&nbsp; By Market Cap</div>'
                f'<div class="fm-bar">{bar}</div><div>{legend}</div>'
                f'<div class="fm-legend" style="margin-top:22px">{rows}</div>')

    # ---------------------------------------------------------------- top gainers / losers
    def movers(df):
        if df.empty:
            return f'<div style="color:{ui.MUTED};padding:10px 0">None right now.</div>'
        return '<div class="fm-list">' + "".join(
            f'<div class="row"><div><div class="sym">{esc(r.symbol)}</div><div class="meta">{esc(r.sector)}</div></div>'
            f'<div class="r"><div class="big" style="color:{ui.pnl_color(r.pnl)}">{pct(r.pnl_pct)}</div>'
            f'<div class="meta">{inr(r.pnl, sign=True)}</div></div></div>' for r in df.itertuples()) + "</div>"

    left, right = st.columns(2)
    with left, st.container(border=True, key="card_gain", height="stretch"):
        st.html('<div class="fm-h">Top Gainers</div>'
                + movers(h[h.pnl > 0].sort_values("pnl_pct", ascending=False).head(5)))
    with right, st.container(border=True, key="card_lose", height="stretch"):
        st.html('<div class="fm-h">Top Losers</div>' + movers(h[h.pnl < 0].sort_values("pnl_pct").head(5)))
