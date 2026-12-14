"""IPOs (project report, Figure 3.6): dates, grey-market premium, subscription by investor category
and the 0-100 listing-gain confidence score with its band."""
import datetime as dt

import numpy as np
import pandas as pd
import plotly.express as px
import streamlit as st

from fm import db, ipo, ui
from fm.ui import esc, inr

# ---------------------------------------------------------------- header
head = st.columns([3.2, 1.5], vertical_alignment="top")
with head[0]:
    ui.page_header("IPOs", "Open, upcoming and just-closed IPOs. Dates, price band and live subscription come from "
                           "NSE; the grey-market premium is scraped from ipowatch.in.")
with head[1]:
    force = st.button("Refresh", icon=":material/refresh:", key="ipo_refresh")
    with st.spinner("Loading IPOs…"):
        feed, fetched_at, problems = ipo.get_feed(force=force)
    nse_bad = any("NSE" in p for p in problems)
    gmp_bad = any("grey-market" in p for p in problems)
    when = ui.ago(fetched_at) if fetched_at else "never"
    line = lambda bad, txt: (f'<div><span class="fm-dot{" red" if bad else ""}"></span>{txt}</div>')
    st.html(f'<div style="text-align:right;color:{ui.MUTED};font-size:.82rem;line-height:1.8">'
            + line(nse_bad, f"NSE · {when}") + line(gmp_bad, f"GMP · ipowatch.in · {when}") + "</div>")

issues = ipo.with_manual_and_overrides(feed)
for p in problems:
    st.warning(p + " You can still add IPOs and numbers yourself at the bottom of this page.")

with st.expander("How to read this page"):
    st.markdown("""
The meter estimates the **listing-day opening gain** and turns it into a 0–100 score (project report, Section 3.4.6).

* **Main board:** model from big-institution (QIB) demand `m = −20.69 + 9.292 × ln(1 + QIB times)`,
  blended 50/50 with the GMP %. If only one is available, that one is used.
* **SME:** `0.934 × GMP %`, kept between −20% and +90%.
* **Score** = 100 ÷ (1 + e^(−gain/12)). A flat listing = 50.

| Score | Band | Roughly means |
|---|---|---|
| 73–100 | :green[**Strong**] | expected gain ≈ +12% or more |
| 55–72 | :orange[**Moderate**] | small gain (≈ +2% to +12%) |
| 40–54 | :gray[**Weak**] | roughly flat (≈ −5% to +2%) |
| 0–39 | :red[**Avoid**] | may open below issue price |

Allotment and listing dates marked *est.* follow the T+1 / T+3 working-day timetable after the issue closes.
QIB numbers are only final on the last day, so scores during the issue are provisional. GMP is **unofficial**.
This is a guide, not a guarantee, and not investment advice.
""")

watched = {w["ipo_key"] for w in db.query("SELECT ipo_key FROM ipo_watch")}

# ---------------------------------------------------------------- filters
bar = st.columns([2.2, 2.2, 1.4], vertical_alignment="center")
board = bar[0].segmented_control("Board", ["All boards", "Main-board", "SME"], default="All boards",
                                 key="ipo_board", label_visibility="collapsed")
search = bar[1].text_input("Search", placeholder="Search name or symbol", key="ipo_search",
                           label_visibility="collapsed", icon=":material/search:")
with bar[2].popover("Add to watchlist", icon=":material/add:", width="stretch"):
    cands = [i for i in issues if i["key"] not in watched and i["status"] in ("open", "upcoming", "closed")]
    if cands:
        pick_w = st.selectbox("IPO", cands, format_func=lambda i: i["name"], key="ipo_watch_pick")
        if st.button("Watch this IPO", type="primary", key="ipo_watch_add"):
            db.execute("INSERT OR REPLACE INTO ipo_watch(ipo_key,name,open_date,close_date,added_at) VALUES(?,?,?,?,?)",
                       (pick_w["key"], pick_w["name"], str(pick_w.get("open") or ""), str(pick_w.get("close") or ""),
                        str(dt.date.today())))
            st.rerun()
    else:
        st.caption("Every current IPO is already on your watchlist.")


def keep(i):
    if board == "Main-board" and i.get("board") == "sme":
        return False
    if board == "SME" and i.get("board") != "sme":
        return False
    q = (search or "").strip().lower()
    return not q or q in (i.get("name") or "").lower() or q in (i.get("symbol") or "").lower()


shown = [i for i in issues if keep(i)]


# ---------------------------------------------------------------- table
def workday(d, n):
    return pd.Timestamp(np.busday_offset(np.datetime64(d), n, roll="forward")).date() if d else None


def fmt_d(d):
    return d.strftime("%d/%m/%y") if d else "–"


def status_cell(i):
    s, o, c = i["status"], i.get("open"), i.get("close")
    if s == "open":
        pills = ui.chip("Open", "open") + (ui.chip("Last day", "last") if c == dt.date.today() else "")
    elif s == "upcoming":
        pills = ui.chip("Upcoming", "up")
    elif s == "closed":
        pills = ui.chip("Closed", "closed")
    else:
        pills = ui.chip("Listed", "closed")
    rng = f"{fmt_d(o)} – {fmt_d(c)}" if o and c else ""
    return f'<td class="l">{pills}<div class="co">{rng}</div></td>'


def company_cell(i):
    chips = ui.chip("SME", "sme") if i.get("board") == "sme" else ui.chip("Main-board", "board")
    sym = esc(i.get("symbol")) if i.get("symbol") and i.get("source") == "NSE" else ""
    extra = "" if i.get("source") == "NSE" else '<span class="co" style="margin-left:6px">no NSE data</span>'
    first = f'{sym} {chips}' if sym else chips.replace("margin-left:6px", "")
    star = '<span title="On your watchlist" style="color:#f0b35a">★ </span>' if i["key"] in watched else ""
    return (f'<td class="l"><div class="sym" style="font-size:1rem">{star}{esc(i["name"])}</div>'
            f'<div class="co">{first}{extra}</div></td>')


def subs_cell(i):
    tot = i.get("total_x")
    if tot is None:
        if i["status"] == "upcoming" and i["key"] in watched:
            return f'<td>{ui.chip("🔔 Notifying", "bell")}</td>'
        return '<td class="muted">–</td>'
    cats = " &nbsp;".join(f'{n} <span style="color:{ui.GREEN}">{v:.2f}x</span>'
                          for n, v in (("Retail", i.get("retail")), ("NII", i.get("nii")), ("QIB", i.get("qib")))
                          if v is not None)
    return (f'<td><div style="color:{ui.GREEN};font-weight:700;font-size:1.05rem">{tot:.2f}x</div>'
            f'<div class="small muted">{cats}</div></td>')


def gmp_cell(i):
    g = i.get("gmp_pct")
    if g is None:
        return '<td class="muted">–</td>'
    return f'<td style="color:{ui.pnl_color(g)}">{g:+.2f}%</td>'


def table(rows, full=True, highlight=False):
    head_cells = ['<th class="l">Company</th>', '<th class="l">Status</th>']
    if full:
        head_cells += ["<th>Allotment</th>", "<th>Listing date</th>"]
    head_cells += ["<th>GMP</th>", "<th>Subscribed</th>", '<th class="l" style="padding-left:24px">Confidence</th>']
    body = []
    for i in rows:
        m = i.get("meter")
        cells = company_cell(i) + status_cell(i)
        if full:
            allot = workday(i.get("close"), 1)
            listing, est = (i.get("listing"), False) if i.get("listing") else (workday(i.get("close"), 3), True)
            cells += f"<td>{fmt_d(allot)}</td>"
            cells += f'<td>{fmt_d(listing)}{"<div class=small muted>est.</div>" if est and listing else ""}</td>'
        cells += gmp_cell(i) + subs_cell(i)
        cells += f'<td class="l" style="padding-left:24px">{ui.meter(m["score"] if m else None, m["band"] if m else "")}</td>'
        body.append(f"<tr>{cells}</tr>")
    st.html(f'<div class="fm-wrap{" hl" if highlight else ""}"><table class="fm-table"><thead><tr>'
            + "".join(head_cells) + "</tr></thead><tbody>" + "".join(body) + "</tbody></table></div>")


def section(title, n):
    st.html(f'<div class="fm-section">⌄&nbsp; {esc(title)} <span style="color:{ui.MUTED}">· {n}</span></div>')


order = {"open": 0, "upcoming": 1, "closed": 2, "listed": 3}
watch_rows = sorted([i for i in shown if i["key"] in watched], key=lambda i: (order[i["status"]], i.get("close") or dt.date.max))
open_rows = [i for i in shown if i["status"] == "open"]
up_rows = [i for i in shown if i["status"] == "upcoming"]
closed_rows = [i for i in shown if i["status"] == "closed"]

if watch_rows:
    section("Watchlist", len(watch_rows))
    table(watch_rows, full=True, highlight=True)

section("Open & upcoming", len(open_rows) + len(up_rows))
if open_rows or up_rows:
    if open_rows:
        st.html(f'<div class="fm-section" style="margin:6px 0 6px 14px;color:{ui.BLUE}">⌄ Open · {len(open_rows)}</div>')
        table(open_rows, full=False)
    if up_rows:
        st.html(f'<div class="fm-section" style="margin:12px 0 6px 14px;color:{ui.BLUE}">⌄ Upcoming · {len(up_rows)}</div>')
        table(up_rows, full=False)
else:
    st.caption("No open or upcoming IPOs match.")

if closed_rows:
    section("Closed, not listed", len(closed_rows))
    table(closed_rows, full=True)

# ---------------------------------------------------------------- one IPO in detail
st.html('<div class="fm-h" style="margin-top:18px">Look at one IPO</div>')
live = [i for i in issues if i["status"] in ("open", "upcoming", "closed")]
if live:
    with st.container(border=True, key="card_ipo_detail"):
        pick = st.selectbox("IPO", live, format_func=lambda i: f"{i['name']} ({i['status']})", key="ipo_pick")
        m = pick.get("meter")
        bc = ui.BAND_COLOR.get(m["band"], ui.GREY) if m else ui.GREY
        st.html(ui.kpi_grid([
            ui.kpi("Confidence score", f"{m['score']:.0f} / 100" if m else "–", value_color=bc if m else None),
            ui.kpi("Expected opening gain", f"{m['expected']:+.1f}%" if m else "–", m["basis"] if m else None),
            ui.kpi("Band", esc(m["band"]) if m else "–", value_color=bc if m else None),
            ui.kpi("Money for 1 lot", inr(pick["lot"] * pick["price_high"])
                   if pick.get("lot") and pick.get("price_high") else "–"),
        ], columns=4))
        if m:
            st.info(f"**Suggests: {m['action']}**", icon=":material/lightbulb:")
            st.caption(f"Based on: {m['basis']}. Unofficial GMP and provisional subscription numbers; not investment advice.")

        hist = ipo.gmp_history(pick["key"])
        if len(hist) >= 2:
            fig = px.line(hist, x="date", y="gmp", markers=True, labels={"gmp": "GMP ₹", "date": ""})
            fig.update_traces(line_color=ui.BLUE)
            fig.update_layout(height=240, margin=dict(l=0, r=0, t=10, b=0))
            st.plotly_chart(fig, width="stretch", theme=None, config={"displayModeBar": False})
        elif len(hist) == 1:
            st.caption("GMP history builds up as you open this page on different days.")

        c = st.columns(2)
        if pick["key"] in watched:
            if c[0].button("Remove from watchlist", icon=":material/delete:", width="stretch"):
                db.execute("DELETE FROM ipo_watch WHERE ipo_key=?", (pick["key"],))
                st.rerun()
        elif c[0].button("Watch (remind me)", icon=":material/notifications:", width="stretch"):
            db.execute("INSERT OR REPLACE INTO ipo_watch(ipo_key,name,open_date,close_date,added_at) VALUES(?,?,?,?,?)",
                       (pick["key"], pick["name"], str(pick.get("open") or ""), str(pick.get("close") or ""),
                        str(dt.date.today())))
            st.rerun()
        if c[1].button("I applied for this IPO", icon=":material/fact_check:", width="stretch"):
            db.execute("INSERT INTO ipo_applications(name,board,applied_on,lots,amount,issue_price,score_at_allotment,band_at_allotment)"
                       " VALUES(?,?,?,?,?,?,?,?)",
                       (pick["name"], pick.get("board", "main"), str(dt.date.today()), 1,
                        (pick.get("lot") or 0) * (pick.get("price_high") or 0), pick.get("price_high"),
                        m["score"] if m else None, m["band"] if m else None))
            st.success("Added to IPO Allotment. Update the details there.")

# ---------------------------------------------------------------- manual numbers
with st.expander("Add or correct IPO numbers", icon=":material/edit:"):
    st.write("Automatic data missing or wrong? Type the numbers you see on your broker app / NSE and the meter updates.")
    names = {i["key"]: i["name"] for i in issues}
    k = st.selectbox("IPO", [None] + list(names), format_func=lambda x: "— choose —" if x is None else names[x],
                     key="ov_pick")
    if k:
        cur = next(i for i in issues if i["key"] == k)
        with st.form("ov"):
            c = st.columns(3)
            gmp = c[0].number_input("GMP ₹ per share", value=float(cur.get("gmp") or 0.0), step=1.0)
            qib = c[1].number_input("QIB subscription (times)", value=float(cur.get("qib") or 0.0), step=0.5)
            tot = c[2].number_input("Total subscription (times)", value=float(cur.get("total_x") or 0.0), step=0.5)
            c = st.columns(3)
            nii = c[0].number_input("NII (times)", value=float(cur.get("nii") or 0.0), step=0.5)
            ret = c[1].number_input("Retail (times)", value=float(cur.get("retail") or 0.0), step=0.5)
            size = c[2].number_input("Issue size ₹ crore", value=float(cur.get("issue_size_cr") or 0.0), step=1.0)
            brd = st.segmented_control("Board", ["main", "sme"], default="sme" if cur.get("board") == "sme" else "main")
            st.caption("Leave a field at 0 if you don't know it (0 means 'unknown', except GMP).")
            if st.form_submit_button("Save numbers", type="primary"):
                nz = lambda v: v if v else None
                db.execute("INSERT OR REPLACE INTO ipo_overrides(ipo_key,gmp,qib,nii,retail,total,issue_size_cr,board,updated_at)"
                           " VALUES(?,?,?,?,?,?,?,?,?)", (k, gmp, nz(qib), nz(nii), nz(ret), nz(tot), nz(size),
                                                         brd or "main", dt.datetime.now().isoformat()))
                db.execute("INSERT OR REPLACE INTO ipo_gmp_history(ipo_key,date,gmp) VALUES(?,?,?)",
                           (k, str(dt.date.today()), gmp))
                st.rerun()
        if cur.get("overridden") and st.button("Remove my numbers (use automatic data)"):
            db.execute("DELETE FROM ipo_overrides WHERE ipo_key=?", (k,))
            st.rerun()

    st.divider()
    st.write("**Add an IPO that isn't listed** (e.g. a BSE SME issue)")
    with st.form("manual", clear_on_submit=True):
        c = st.columns(3)
        name = c[0].text_input("Company name")
        mboard = c[1].selectbox("Board", ["main", "sme"])
        lot = c[2].number_input("Lot size (shares)", min_value=0, step=1)
        c = st.columns(3)
        od = c[0].date_input("Opens", format="DD/MM/YYYY")
        cd = c[1].date_input("Closes", value=dt.date.today() + dt.timedelta(days=2), format="DD/MM/YYYY")
        ld = c[2].date_input("Listing", value=dt.date.today() + dt.timedelta(days=5), format="DD/MM/YYYY")
        c = st.columns(3)
        lo = c[0].number_input("Price band low ₹", min_value=0.0)
        hi = c[1].number_input("Price band high ₹", min_value=0.0)
        sz = c[2].number_input("Issue size ₹ crore", min_value=0.0)
        if st.form_submit_button("Add IPO") and name:
            db.execute("INSERT INTO ipo_manual(name,board,open_date,close_date,listing_date,price_low,price_high,lot_size,issue_size_cr)"
                       " VALUES(?,?,?,?,?,?,?,?,?)", (name, mboard, str(od), str(cd), str(ld), lo or hi, hi or lo, lot, sz or None))
            st.rerun()
    manual = db.query("SELECT id, name FROM ipo_manual")
    if manual:
        dm = st.selectbox("Delete an IPO you added", [None] + manual, format_func=lambda m: "–" if m is None else m["name"])
        if dm and st.button("Delete IPO"):
            db.execute("DELETE FROM ipo_manual WHERE id=?", (dm["id"],))
            st.rerun()
