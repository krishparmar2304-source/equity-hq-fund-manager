"""Display helpers shared by all pages: number formatting, the dark "Fund Manager" theme
(as in the project report, Figures 3.4-3.6) and small HTML building blocks (cards, chips, tables)."""
import datetime as dt
import html
import math
import os
import time

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

# ---------------------------------------------------------------- palette
BG = "#0f1720"
CARD = "#141d27"
BORDER = "#26313d"
TEXT = "#e6edf3"
MUTED = "#8b98a5"
BLUE = "#5b9fd6"
GREEN = "#7bd389"
RED = "#f07070"
ORANGE = "#f0a64a"
GREY = "#9aa5b1"
SERIES = ["#d4a85a", "#e0a3a8", "#8fc479", "#7fb2dc", "#c9826b", "#b98ad6", "#6cc3b5", "#e8a24a",
          "#a3b4c6", "#d98fb3"]
BAND_COLOR = {"Strong": GREEN, "Moderate": ORANGE, "Weak": GREY, "Avoid": RED}
CAP_COLOR = {"Large": "#d4a85a", "Mid": "#e0a3a8", "Small": "#8fc479", "Unknown": GREY}


# ---------------------------------------------------------------- numbers
def hidden():
    """True when the eye button has hidden amounts (for screen sharing)."""
    try:
        return bool(st.session_state.get("hide_values"))
    except Exception:
        return False


def inr(x, decimals=0, sign=False):
    """Indian-style rupees: ₹2,37,434"""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    if hidden():
        return "₹ ••••"
    neg = x < 0
    x = abs(x)
    whole = int(x)
    frac = f"{x - whole:.{decimals}f}"[1:] if decimals else ""
    s = str(whole)
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    pre = "-" if neg else ("+" if sign and x > 0 else "")
    return f"{pre}₹{s}{frac}"


def pct(x, sign=True):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "–"
    return f"{x:+.2f}%" if sign else f"{x:.2f}%"


def pnl_color(v):
    if v is None or (isinstance(v, float) and math.isnan(v)) or v == 0:
        return TEXT
    return GREEN if v > 0 else RED


def color_pnl(v):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    return f"color: {GREEN}" if v > 0 else (f"color: {RED}" if v < 0 else "")


def styled(df: pd.DataFrame, money=(), pcts=(), pnl_cols=(), num=(), extra=None):
    fmt = {c: (lambda v: inr(v)) for c in money if c in df.columns}
    fmt.update({c: (lambda v: pct(v)) for c in pcts if c in df.columns})
    fmt.update({c: "{:,.2f}" for c in num if c in df.columns})
    fmt.update(extra or {})
    sty = df.style.format(fmt, na_rep="–")
    cols = [c for c in pnl_cols if c in df.columns]
    if cols:
        sty = sty.map(color_pnl, subset=cols)
    return sty


def esc(s):
    return html.escape("" if s is None else str(s))


def ago(when):
    """'just now', '13m ago', '2h ago', '3d ago'."""
    if when is None:
        return "never"
    if isinstance(when, str):
        when = pd.Timestamp(when).to_pydatetime()
    if isinstance(when, (int, float)):
        when = dt.datetime.fromtimestamp(when)
    s = (dt.datetime.now() - when).total_seconds()
    if s < 60:
        return "just now"
    if s < 3600:
        return f"{int(s // 60)}m ago"
    if s < 86400:
        return f"{int(s // 3600)}h ago"
    return f"{int(s // 86400)}d ago"


# ---------------------------------------------------------------- theme
CSS = f"""
<style>
[data-testid="stAppViewContainer"] {{
  background: radial-gradient(1200px 600px at 20% -10%, #1d3550 0%, rgba(15,23,32,0) 60%),
              linear-gradient(180deg, #132131 0%, {BG} 40%, #0d141c 100%);
}}
[data-testid="stHeader"] {{ background: transparent; }}
[data-testid="stSidebar"] {{ background: #111922; border-right: 1px solid #1d2731; }}
[data-testid="stSidebarHeader"] {{ padding: 1rem 1rem .25rem 1rem; height: auto; }}
[data-testid="stSidebarHeader"] > div:has([data-testid="stSidebarLogo"]),
[data-testid="stSidebarHeader"] div:has(> [data-testid="stSidebarLogo"]) {{ flex: 1 1 auto; width: 100%; }}
[data-testid="stSidebarLogo"] {{ width: 100% !important; height: auto !important; max-height: none !important; max-width: 100% !important; }}
[data-testid="stNavSectionHeader"] {{ text-transform: uppercase; letter-spacing: .14em; font-size: .72rem !important;
  color: {MUTED} !important; font-weight: 600; }}
[data-testid="stSidebarNavLink"] {{ border-radius: 999px; padding: .45rem .9rem; margin: 1px 0; }}
[data-testid="stSidebarNavLink"] span {{ color: #c9d3dc; font-size: .98rem; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: {BLUE} !important; }}
[data-testid="stSidebarNavLink"][aria-current="page"] span {{ color: #0d1722 !important; font-weight: 600; }}
h1, h2, h3 {{ letter-spacing: -.01em; }}
[data-testid="stVerticalBlockBorderWrapper"]:has(> div > [data-testid="stVerticalBlock"]) {{ border-radius: 16px; }}
div[class*="st-key-card"] {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 16px; padding: 22px 26px; }}
[data-testid="stMetric"] {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 14px; padding: 16px 20px; }}
[data-testid="stMetricLabel"] p {{ text-transform: uppercase; letter-spacing: .12em; font-size: .75rem; color: {MUTED}; }}

.fm-title {{ font-size: 2rem; font-weight: 700; color: {TEXT}; margin: 0; line-height: 1.2; }}
.fm-sub {{ color: {MUTED}; margin-top: 4px; font-size: .98rem; }}
.fm-dot {{ display:inline-block; width:7px; height:7px; border-radius:50%; background:{GREEN}; margin-right:8px; vertical-align: middle; }}
.fm-dot.red {{ background:{RED}; }} .fm-dot.amber {{ background:{ORANGE}; }}
.fm-label {{ text-transform: uppercase; letter-spacing: .14em; font-size: .74rem; color: {MUTED}; font-weight: 600; }}
.fm-grid {{ display:grid; gap:18px; }}
.fm-card {{ background:{CARD}; border:1px solid {BORDER}; border-radius:16px; padding:24px 26px; }}
.fm-card .v {{ font-size:1.55rem; font-weight:700; color:{TEXT}; margin-top:12px; }}
.fm-card .s {{ font-size:.85rem; color:{MUTED}; margin-top:6px; }}
.fm-hero {{ background:linear-gradient(160deg,#69a9df,#5596cf); border:none; }}
.fm-hero .fm-label, .fm-hero .s {{ color:#1b3550; }}
.fm-hero .v {{ font-size:2.4rem; color:#0d1722; }}
.fm-hero .d {{ color:#0d1722; font-weight:600; margin-top:18px; font-size:1.02rem; }}
.fm-h {{ font-size:1.25rem; font-weight:600; color:{TEXT}; margin:0; }}
.fm-pill {{ display:inline-block; padding:8px 16px; border-radius:12px; font-weight:600; font-size:.95rem; }}
.fm-pill.good {{ background:#1d3a2a; color:{GREEN}; border:1px solid #2f5c40; }}
.fm-pill.bad {{ background:#3a1f22; color:{RED}; border:1px solid #5c2f33; }}
.fm-chip {{ display:inline-block; padding:2px 8px; border-radius:6px; font-size:.68rem; font-weight:700; letter-spacing:.06em;
  text-transform:uppercase; vertical-align:middle; margin-left:6px; }}
.fm-chip.res {{ background:#4a3416; color:#f0b35a; }}
.fm-chip.open {{ background:#1d3a2a; color:{GREEN}; margin-left:0; }}
.fm-chip.last {{ background:#4a3416; color:#f0b35a; }}
.fm-chip.up {{ background:#173248; color:#7fc0ef; margin-left:0; }}
.fm-chip.closed {{ background:#2a323c; color:{GREY}; margin-left:0; }}
.fm-chip.board {{ background:#232c36; color:{GREY}; font-weight:600; }}
.fm-chip.sme {{ background:#4a3416; color:#f0b35a; font-weight:600; }}
.fm-chip.bell {{ background:#173248; color:#7fc0ef; border:1px solid #2b5878; padding:4px 10px; border-radius:999px;
  font-size:.75rem; letter-spacing:0; text-transform:none; margin:0; }}
.fm-list .row {{ display:flex; justify-content:space-between; align-items:flex-start; padding:10px 0; }}
.fm-list .sym {{ font-weight:700; font-size:1.08rem; color:{TEXT}; letter-spacing:.02em; }}
.fm-list .meta {{ color:{MUTED}; font-size:.85rem; margin-top:2px; }}
.fm-list .r {{ text-align:right; }}
.fm-list .big {{ font-weight:700; font-size:1.08rem; }}
.fm-legend .row {{ display:flex; justify-content:space-between; padding:5px 0; color:{TEXT}; font-size:1rem; }}
.fm-legend .row span:last-child {{ color:{MUTED}; }}
.fm-sw {{ display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:12px; }}
.fm-bar {{ display:flex; height:12px; border-radius:999px; overflow:hidden; margin:18px 0 12px; }}
.fm-table {{ width:100%; border-collapse:collapse; font-size:.95rem; }}
.fm-table th {{ text-transform:uppercase; letter-spacing:.12em; font-size:.72rem; color:{MUTED}; font-weight:600;
  text-align:right; padding:10px 10px; border-bottom:1px solid {BORDER}; white-space:nowrap; }}
.fm-table th.l, .fm-table td.l {{ text-align:left; white-space:normal; }}
.fm-table td {{ white-space:nowrap; padding:12px 10px; border-bottom:1px solid #1e2833; text-align:right; color:{TEXT}; vertical-align:middle; }}
.fm-table tr:last-child td {{ border-bottom:none; }}
.fm-table .sym {{ font-weight:700; letter-spacing:.02em; }}
.fm-table .co {{ color:{MUTED}; font-size:.82rem; margin-top:3px; }}
.fm-table .small {{ font-size:.8rem; }}
.fm-table .muted {{ color:{MUTED}; }}
.fm-wrap {{ background:{CARD}; border:1px solid {BORDER}; border-radius:14px; padding:4px 14px; overflow-x:auto; }}
.fm-wrap.hl tr {{ background:#1a2531; }}
.fm-meter {{ display:flex; align-items:center; gap:10px; justify-content:flex-start; }}
.fm-meter .n {{ font-weight:700; font-size:1.2rem; min-width:30px; text-align:right; }}
.fm-meter .b {{ font-size:.68rem; font-weight:700; letter-spacing:.08em; text-transform:uppercase; }}
.fm-meter .track {{ width:70px; height:4px; border-radius:4px; background:#2a3440; margin-top:4px; }}
.fm-meter .fill {{ height:4px; border-radius:4px; }}
.fm-section {{ text-transform:uppercase; letter-spacing:.14em; font-size:.78rem; color:{MUTED}; font-weight:600; margin:18px 0 8px; }}
.fm-section b {{ color:{TEXT}; }}
</style>
"""



def _plotly_template():
    t = go.layout.Template()
    t.layout = go.Layout(
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        font=dict(color=TEXT, family="Segoe UI, Helvetica, Arial, sans-serif"),
        colorway=SERIES,
        xaxis=dict(gridcolor="#1f2933", zerolinecolor="#1f2933", linecolor="#26313d"),
        yaxis=dict(gridcolor="#1f2933", zerolinecolor="#1f2933", linecolor="#26313d"),
        hoverlabel=dict(bgcolor="#1b2530", bordercolor="#2b3744", font_color=TEXT),
        legend=dict(bgcolor="rgba(0,0,0,0)"),
    )
    return t


def apply_theme():
    """Called once per run from app.py: brand card in the sidebar, colours, Plotly template."""
    st.logo(os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets", "brand.svg"), size="large")
    st.html(CSS)
    pio.templates["fm"] = _plotly_template()
    pio.templates.default = "plotly_dark+fm"


def html_block(s):
    st.html(s)


# ---------------------------------------------------------------- building blocks
def page_header(title, caption=None, status=None):
    """Big page title, grey sub-line and an optional green-dot status line."""
    out = f'<div class="fm-title">{esc(title)}</div>'
    if caption:
        out += f'<div class="fm-sub">{caption}</div>'
    if status:
        out += f'<div class="fm-sub"><span class="fm-dot"></span>{status}</div>'
    st.html(out)


def kpi(label, value, sub=None, value_color=None, sub_color=None, hero=False, delta=None, style=""):
    vc = f' style="color:{value_color}"' if value_color else ""
    sc = f' style="color:{sub_color}"' if sub_color else ""
    out = (f'<div class="fm-card{" fm-hero" if hero else ""}" style="{style}">'
           f'<div class="fm-label">{esc(label)}</div>')
    out += f'<div class="v"{vc}>{value}</div>'
    if delta:
        out += f'<div class="d">{delta}</div>'
    if sub:
        out += f'<div class="s"{sc}>{sub}</div>'
    return out + "</div>"


def kpi_grid(cards, columns=4):
    return f'<div class="fm-grid" style="grid-template-columns:repeat({columns},minmax(0,1fr))">{"".join(cards)}</div>'


def chip(text, kind):
    return f'<span class="fm-chip {kind}">{esc(text)}</span>'


def meter(score, band_name):
    if score is None:
        return f'<span class="muted">–</span>'
    c = BAND_COLOR.get(band_name, GREY)
    return (f'<div class="fm-meter"><span class="n" style="color:{c}">{score:.0f}</span>'
            f'<div><div class="b" style="color:{c}">{esc(band_name)}</div>'
            f'<div class="track"><div class="fill" style="width:{max(4, min(100, score)):.0f}%;background:{c}"></div></div></div></div>')


def two_line(top, bottom, color=None):
    c = f' style="color:{color}"' if color else ""
    return f'<div{c}>{top}</div><div class="small"{c}>{bottom}</div>'


def demo_banner():
    if os.getenv("FM_DEMO") == "1":
        st.warning("Demo mode: prices and data are made up for testing.", icon="🧪")


# ---------------------------------------------------------------- refresh controls
AUTO_CHOICES = {"Off": 0, "5m": 5, "15m": 15, "30m": 30}


def auto_refresh(minutes, on_refresh):
    """Re-runs the page every `minutes` (0 = off), clearing cached prices first."""
    if not minutes:
        return

    @st.fragment(run_every=30)
    def _tick():
        last = st.session_state.get("_auto_last", time.time())
        st.session_state.setdefault("_auto_last", last)
        if time.time() - last >= minutes * 60:
            st.session_state["_auto_last"] = time.time()
            on_refresh()
            st.rerun(scope="app")

    _tick()
