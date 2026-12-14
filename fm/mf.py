"""Mutual funds: NAV history from mfapi.in (free, sourced from AMFI) and SIP valuation."""
import datetime as dt
import json
import os

import numpy as np
import pandas as pd
import requests

from . import db
from .portfolio import xirr

DEMO = os.getenv("FM_DEMO") == "1"
API = "https://api.mfapi.in/mf"
HEADERS = {"User-Agent": "Mozilla/5.0 (EquityHQ Fund Manager)"}


def search_schemes(text):
    """Search fund names. Returns list of {schemeCode, schemeName}."""
    if not text or len(text) < 3:
        return []
    if DEMO:
        return [{"schemeCode": 100000 + i, "schemeName": f"{text.title()} Flexi Cap Fund - Direct Plan - Growth (demo {i})"}
                for i in range(3)]
    try:
        r = requests.get(f"{API}/search", params={"q": text}, headers=HEADERS, timeout=15)
        r.raise_for_status()
        return r.json()[:40]
    except Exception:
        return []


def nav_history(scheme_code, max_age_hours=12):
    """Returns (scheme_name, Series of NAV indexed by date, oldest first)."""
    code = str(scheme_code)
    rows = db.query("SELECT * FROM nav_cache WHERE scheme_code=?", (code,))
    data = None
    if rows:
        age = dt.datetime.now() - dt.datetime.fromisoformat(rows[0]["fetched_at"])
        if age < dt.timedelta(hours=max_age_hours):
            data = json.loads(rows[0]["json"])
    if data is None:
        data = _download(code)
        if data:
            db.execute("INSERT OR REPLACE INTO nav_cache(scheme_code,scheme_name,json,fetched_at) VALUES(?,?,?,?)",
                       (code, data["name"], json.dumps(data), dt.datetime.now().isoformat()))
        elif rows:                       # offline: use old copy
            data = json.loads(rows[0]["json"])
    if not data:
        return None, pd.Series(dtype=float)
    s = pd.Series({pd.Timestamp(d): float(v) for d, v in data["navs"]}).sort_index()
    return data["name"], s


def _download(code):
    if DEMO:
        rng = np.random.default_rng(int(code))
        days = pd.bdate_range("2015-01-01", dt.date.today())
        navs = 20 * np.exp(np.cumsum(rng.normal(0.0005, 0.009, len(days))))
        return {"name": f"Demo Fund {code} - Direct Growth",
                "navs": [(str(d.date()), round(float(n), 4)) for d, n in zip(days, navs)]}
    try:
        r = requests.get(f"{API}/{code}", headers=HEADERS, timeout=20)
        r.raise_for_status()
        j = r.json()
        navs = []
        for item in j.get("data", []):
            try:
                d = dt.datetime.strptime(item["date"], "%d-%m-%Y").date()
                navs.append((str(d), float(item["nav"])))
            except Exception:
                continue
        if not navs:
            return None
        return {"name": j.get("meta", {}).get("scheme_name", str(code)), "navs": navs}
    except Exception:
        return None


# ---------------------------------------------------------------- SIP maths
def _month_day(year, month, day):
    last = (dt.date(year + (month == 12), month % 12 + 1, 1) - dt.timedelta(days=1)).day
    return dt.date(year, month, min(day, last))


def sip_due_dates(start, end, sip_day):
    start = pd.Timestamp(start).date()
    end = pd.Timestamp(end).date()
    out = []
    y, m = start.year, start.month
    while True:
        d = _month_day(y, m, sip_day)
        if d > end:
            break
        if d >= start:
            out.append(d)
        m += 1
        if m > 12:
            y, m = y + 1, 1
    return out


def next_due(sip):
    today = dt.date.today()
    if sip.get("end_date") and pd.Timestamp(sip["end_date"]).date() < today:
        return None
    y, m = today.year, today.month
    d = _month_day(y, m, int(sip["sip_day"]))
    if d < today:
        m = m + 1 if m < 12 else 1
        y = y if m != 1 else y + 1
        d = _month_day(y, m, int(sip["sip_day"]))
    return max(d, pd.Timestamp(sip["start_date"]).date())


def value_sip(sip, navs: pd.Series):
    """Each instalment buys units at the NAV of its date; on a holiday it moves to the next NAV date.
    Instalment grows by stepup_pct every 12 months."""
    if navs.empty:
        return None
    today = dt.date.today()
    end = min(pd.Timestamp(sip["end_date"]).date(), today) if sip.get("end_date") else today
    start = pd.Timestamp(sip["start_date"]).date()
    rows = []
    for i, due in enumerate(sip_due_dates(start, end, int(sip["sip_day"]))):
        later = navs[navs.index >= pd.Timestamp(due)]
        if later.empty:
            continue                      # NAV not published yet
        nav_date, nav = later.index[0], float(later.iloc[0])
        amount = float(sip["amount"]) * (1 + float(sip["stepup_pct"] or 0) / 100) ** (i // 12)
        rows.append({"due": due, "nav_date": nav_date.date(), "nav": nav, "amount": amount, "units": amount / nav})
    inst = pd.DataFrame(rows)
    latest_nav = float(navs.iloc[-1])
    if inst.empty:
        return {"instalments": inst, "invested": 0, "units": 0, "value": 0, "gain": 0, "gain_pct": 0,
                "xirr": None, "latest_nav": latest_nav, "nav_date": navs.index[-1].date()}
    invested = inst.amount.sum()
    units = inst.units.sum()
    value = units * latest_nav
    flows = [(r.nav_date, -r.amount) for r in inst.itertuples()] + [(navs.index[-1], value)]
    return {"instalments": inst, "invested": invested, "units": units, "value": value,
            "gain": value - invested, "gain_pct": (value / invested - 1) * 100 if invested else 0,
            "xirr": xirr(flows), "latest_nav": latest_nav, "nav_date": navs.index[-1].date()}


def value_lumpsum(row, navs: pd.Series):
    if navs.empty:
        return None
    later = navs[navs.index >= pd.Timestamp(row["date"])]
    if later.empty:
        return None
    units = float(row["amount"]) / float(later.iloc[0])
    value = units * float(navs.iloc[-1])
    return {"units": units, "value": value, "gain": value - row["amount"],
            "xirr": xirr([(later.index[0], -row["amount"]), (navs.index[-1], value)])}
