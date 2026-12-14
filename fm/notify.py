"""Reminders for the Notifications page and the bell badge: results dates, SIP instalments,
IPO dates, watchlist price hits and concentration warnings. Everything is worked out from your
own data each time; nothing is sent anywhere."""
import datetime as dt

import pandas as pd

from . import cached, db, ipo, mf
from .ui import inr


def items(h=None):
    """List of dicts: date, kind, icon, text (Markdown). Sorted by date."""
    if h is None:
        h = cached.holdings()
    today = dt.date.today()
    out = []

    def add(d, kind, icon, text):
        out.append({"date": d, "kind": kind, "icon": icon, "text": text})

    if not h.empty:
        for _, r in h.dropna(subset=["results_date"]).iterrows():
            d = pd.Timestamp(r.results_date).date()
            if today <= d <= today + dt.timedelta(days=14):
                add(d, "Results", ":material/event:", f"**{r.symbol}** quarterly results around {d:%d %b} (estimate)")
        for _, r in h[h.weight_pct > 25].iterrows():
            add(today, "Risk", ":material/warning:",
                f"**{r.symbol}** is {r.weight_pct:.0f}% of your portfolio. A single stock above 20–25% is a lot of risk.")
    for s in db.query("SELECT * FROM sips"):
        nd = mf.next_due(s)
        if nd and nd <= today + dt.timedelta(days=5):
            add(nd, "SIP", ":material/event_repeat:", f"SIP **{inr(s['amount'])}** in {s['scheme_name'][:50]} due {nd:%d %b}")
    for w in db.query("SELECT * FROM ipo_watch"):
        od, cd = ipo._date(w["open_date"]), ipo._date(w["close_date"])
        if od and today <= od <= today + dt.timedelta(days=3):
            add(od, "IPO", ":material/rocket_launch:", f"IPO **{w['name']}** opens {od:%d %b}")
        if cd and od and od <= today <= cd:
            add(cd, "IPO", ":material/rocket_launch:",
                f"IPO **{w['name']}** is open now, closes {cd:%d %b}" + (" (last day)" if cd == today else ""))
    wl = db.query("SELECT * FROM watchlist")
    if wl:
        q = cached.quotes(tuple(w["symbol"] for w in wl))
        for w in wl:
            row = q[q.symbol == w["symbol"]] if not q.empty else q
            p = row.price.iloc[0] if len(row) else None
            if p and w["target_buy"] and p <= w["target_buy"]:
                add(today, "Watchlist", ":material/visibility:",
                    f"**{w['symbol']}** at {inr(p, 2)} is at/below your buy price {inr(w['target_buy'], 2)}")
            if p and w["target_sell"] and p >= w["target_sell"]:
                add(today, "Watchlist", ":material/visibility:",
                    f"**{w['symbol']}** at {inr(p, 2)} reached your sell price {inr(w['target_sell'], 2)}")
    return sorted(out, key=lambda x: x["date"])
