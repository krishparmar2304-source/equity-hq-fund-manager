"""IPOs: NSE issue feed, grey-market premium (GMP) and the listing-gain confidence meter.

Websites change often. If automatic data stops working, you can always type the GMP and
subscription numbers yourself on the IPOs page; the meter works the same way.

The confidence meter follows the formulas in the project report (Section 3.4.6):
  main board: m = -20.69 + 9.292 * ln(1 + QIB);  g = 0.5 * GMP% + 0.5 * m
  SME:        g = 0.934 * GMP%, limited to -20% .. +90%
  score = 100 / (1 + e^(-g/12))   Strong >= 73, Moderate 55-72, Weak 40-54, Avoid < 40
"""
import datetime as dt
import json
import math
import os
import re
from io import StringIO

import pandas as pd
import requests

from . import db

DEMO = os.getenv("FM_DEMO") == "1"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0 Safari/537.36")

W_BIAS, W_QIB, GMP_BLEND = -20.69, 9.292, 0.5
SME_SLOPE, SME_LO, SME_HI = 0.934, -20.0, 90.0
SME_THIN_CR = 25.0

REGISTRARS = {
    "KFin Technologies": "https://ipostatus.kfintech.com/",
    "MUFG Intime (Link Intime)": "https://in.mpms.mufg.com/Initial_Offer/public-issues.html",
    "Bigshare Services": "https://ipo.bigshareonline.com/IPO_Status.html",
    "Skyline Financial": "https://www.skylinerta.com/ipo.php",
    "Cameo Corporate": "https://ipostatus.cameoindia.com/",
    "Maashitla Securities": "https://maashitla.com/allotment-status/public-issues",
    "Purva Sharegistry": "https://www.purvashare.com/investor-service/ipo-query",
    "BSE (any registrar)": "https://www.bseindia.com/investors/appli_check.aspx",
    "NSE (any registrar)": "https://www.nseindia.com/invest/check-trades-bids-verify-ipo-bids",
}


def norm(name: str) -> str:
    n = (name or "").lower()
    n = re.sub(r"\b(limited|ltd|ipo|sme|nse|bse|india|the|private|pvt|co|company)\b", " ", n)
    return re.sub(r"[^a-z0-9]", "", n)


def _num(x):
    if x is None:
        return None
    if isinstance(x, (int, float)):
        return None if (isinstance(x, float) and math.isnan(x)) else float(x)
    m = re.search(r"-?\d[\d,]*\.?\d*", str(x).replace("₹", ""))
    if not m:
        return None
    try:
        return float(m.group(0).replace(",", ""))
    except ValueError:
        return None


def _all_nums(x):
    return [float(v.replace(",", "")) for v in re.findall(r"\d[\d,]*\.?\d*", str(x or ""))]


def _date(x):
    if not x:
        return None
    for fmt in ("%d-%b-%Y", "%d-%m-%Y", "%Y-%m-%d", "%d %b %Y", "%b %d, %Y"):
        try:
            return dt.datetime.strptime(str(x).strip(), fmt).date()
        except ValueError:
            continue
    return None


# ---------------------------------------------------------------- NSE
class NSE:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update({"User-Agent": UA, "Accept": "application/json, text/plain, */*",
                               "Accept-Language": "en-US,en;q=0.9", "Referer": "https://www.nseindia.com/market-data/all-upcoming-issues-ipo"})
        try:
            self.s.get("https://www.nseindia.com/", timeout=12)   # sets cookies NSE needs
        except Exception:
            pass

    def get(self, path, params=None):
        try:
            r = self.s.get("https://www.nseindia.com" + path, params=params, timeout=15)
            if r.status_code != 200:
                return None
            return r.json()
        except Exception:
            return None


def _rows(j):
    if isinstance(j, list):
        return j
    if isinstance(j, dict):
        for k in ("data", "dataList", "rows"):
            if isinstance(j.get(k), list):
                return j[k]
    return []


def _nse_issue(r, status_hint):
    name = r.get("companyName") or r.get("company") or r.get("symbol") or ""
    prices = _all_nums(r.get("issuePrice") or r.get("priceRange") or r.get("priceBand"))
    series = str(r.get("series") or r.get("securityType") or "").upper()
    return {
        "key": norm(name), "name": name, "symbol": r.get("symbol"),
        "board": "sme" if "SME" in series or "ST" == series else "main",
        "open": _date(r.get("issueStartDate")), "close": _date(r.get("issueEndDate")),
        "listing": _date(r.get("listingDate")),
        "price_low": min(prices) if prices else None, "price_high": max(prices) if prices else None,
        "lot": _num(r.get("lotSize") or r.get("minBidQuantity")),
        "shares_offered": _num(r.get("noOfSharesOffered")),
        "total_x": _num(r.get("noOfTime")), "status_hint": status_hint, "source": "NSE",
    }


def _category_subs(nse, symbol):
    j = nse.get("/api/ipo-active-category", {"symbol": symbol})
    out = {}
    for r in _rows(j):
        cat = str(r.get("category") or "").lower()
        times = _num(r.get("noOfTime") or r.get("noOfTimes"))
        if times is None:
            continue
        if "qualified" in cat or "qib" in cat:
            out.setdefault("qib", times)
        elif "non institutional" in cat or "non-institutional" in cat or "nii" in cat:
            out.setdefault("nii", times)
        elif "retail" in cat or "rii" in cat:
            out.setdefault("retail", times)
        elif "total" in cat:
            out["total_x"] = times
    return out


def fetch_nse():
    nse = NSE()
    issues = []
    for path, hint in (("/api/ipo-current-issue", "open"), ("/api/all-upcoming-issues?category=ipo", "upcoming")):
        p, _, q = path.partition("?")
        params = dict([q.split("=")]) if q else None
        for r in _rows(nse.get(p, params)):
            iss = _nse_issue(r, hint)
            if iss["name"]:
                if iss["symbol"] and hint == "open":
                    iss.update({k: v for k, v in _category_subs(nse, iss["symbol"]).items() if v is not None})
                issues.append(iss)
    for r in _rows(nse.get("/api/public-past-issues"))[:40]:
        iss = _nse_issue(r, "closed")
        if iss["name"]:
            issues.append(iss)
    return issues


# ---------------------------------------------------------------- GMP (unofficial)
def fetch_gmp():
    """Grey-market premium table from ipowatch.in. Returns list of {key, name, gmp, price, board}."""
    url = "https://ipowatch.in/ipo-grey-market-premium-latest-ipo-gmp/"
    try:
        r = requests.get(url, headers={"User-Agent": UA}, timeout=20)
        r.raise_for_status()
        tables = pd.read_html(StringIO(r.text))
    except Exception:
        return []
    out = []
    for t in tables:
        cols = [str(c).lower() for c in t.columns]
        name_col = next((c for c in t.columns if "ipo" in str(c).lower() and "gmp" not in str(c).lower()
                         and "price" not in str(c).lower()), t.columns[0])
        gmp_col = next((c for c in t.columns if "gmp" in str(c).lower()), None)
        if gmp_col is None:
            continue
        price_col = next((c for c in t.columns if "price" in str(c).lower()), None)
        type_col = next((c for c in t.columns if "type" in str(c).lower()), None)
        for _, row in t.iterrows():
            name = str(row[name_col])
            if not name or name.lower() in ("nan", "ipo name", "current ipos"):
                continue
            gmp = _num(row[gmp_col])
            board = "sme" if (type_col is not None and "sme" in str(row[type_col]).lower()) or " sme" in name.lower() else "main"
            out.append({"key": norm(name), "name": re.sub(r"\s*(IPO|GMP).*$", "", name).strip(), "gmp": gmp,
                        "price": _num(row[price_col]) if price_col is not None else None, "board": board})
        _ = cols
    return out


def _match(key, keys):
    if key in keys:
        return key
    for k in keys:
        if k and key and (k.startswith(key[:10]) or key.startswith(k[:10])) and min(len(k), len(key)) >= 5:
            return k
    return None


# ---------------------------------------------------------------- demo
def _demo_feed():
    t = dt.date.today()
    mk = lambda n, b, o, c, lo, hi, lot, qib, nii, ret, tot, gmp, size: {
        "key": norm(n), "name": n, "symbol": n.split()[0].upper(), "board": b, "open": t + dt.timedelta(o),
        "close": t + dt.timedelta(c), "listing": t + dt.timedelta(c + 3), "price_low": lo, "price_high": hi,
        "lot": lot, "qib": qib, "nii": nii, "retail": ret, "total_x": tot, "gmp": gmp, "issue_size_cr": size,
        "status_hint": None, "source": "demo"}
    return [
        mk("Alpha Infra Limited", "main", -2, 0, 285, 300, 50, 42.5, 60.1, 8.2, 35.0, 75, 1200),
        mk("Bharat Green Energy Ltd", "main", -1, 1, 95, 100, 150, 1.2, 0.8, 2.5, 1.6, 4, 850),
        mk("Coastal Foods Ltd", "sme", -1, 1, 70, 72, 1600, None, None, None, 12.0, 25, 18),
        mk("Delta Software Limited", "main", 3, 5, 440, 462, 32, None, None, None, None, None, 2300),
        mk("Eastern Textiles SME Ltd", "sme", 2, 4, 50, 52, 2400, None, None, None, None, -2, 12),
        mk("Fortune Pharma Limited", "main", -9, -7, 510, 540, 27, 110.0, 80.0, 12.0, 70.0, 150, 3000),
    ]


# ---------------------------------------------------------------- combined feed
def get_feed(force=False, max_age_min=30):
    rows = db.query("SELECT * FROM ipo_cache WHERE key='feed'")
    if rows and not force:
        age = dt.datetime.now() - dt.datetime.fromisoformat(rows[0]["fetched_at"])
        if age < dt.timedelta(minutes=max_age_min):
            return _decode(rows[0]["json"]), rows[0]["fetched_at"], []
    problems = []
    if DEMO:
        issues = _demo_feed()
    else:
        issues = fetch_nse()
        if not issues:
            problems.append("Could not read NSE's IPO list (NSE sometimes blocks automated requests).")
        gmps = fetch_gmp()
        if not gmps:
            problems.append("Could not read grey-market premiums from ipowatch.in.")
        by_key = {}
        for iss in issues:
            if iss["key"] not in by_key or iss["status_hint"] == "open":
                by_key[iss["key"]] = iss
        for g in gmps:
            k = _match(g["key"], by_key.keys())
            if k:
                by_key[k]["gmp"] = g["gmp"]
                if g["board"] == "sme":
                    by_key[k]["board"] = "sme"
            else:   # BSE / SME issue NSE didn't list: keep it with GMP only
                by_key[g["key"]] = {"key": g["key"], "name": g["name"], "board": g["board"], "gmp": g["gmp"],
                                    "price_high": g["price"], "price_low": g["price"], "source": "ipowatch",
                                    "status_hint": None}
        issues = list(by_key.values())
    for iss in issues:
        if iss.get("shares_offered") and iss.get("price_high") and not iss.get("issue_size_cr"):
            iss["issue_size_cr"] = iss["shares_offered"] * iss["price_high"] / 1e7
    if issues:
        db.execute("INSERT OR REPLACE INTO ipo_cache(key,json,fetched_at) VALUES('feed',?,?)",
                   (json.dumps(issues, default=str), dt.datetime.now().isoformat()))
        today = str(dt.date.today())
        for iss in issues:
            if iss.get("gmp") is not None:
                db.execute("INSERT OR REPLACE INTO ipo_gmp_history(ipo_key,date,gmp) VALUES(?,?,?)",
                           (iss["key"], today, iss["gmp"]))
        return issues, dt.datetime.now().isoformat(), problems
    if rows:
        problems.append("Showing the last saved list.")
        return _decode(rows[0]["json"]), rows[0]["fetched_at"], problems
    return [], None, problems


def _decode(js):
    issues = json.loads(js)
    for iss in issues:
        for k in ("open", "close", "listing"):
            if iss.get(k):
                iss[k] = _date(iss[k])
    return issues


def with_manual_and_overrides(issues):
    """Add IPOs you typed in yourself, then apply your own GMP / subscription numbers."""
    issues = [dict(i) for i in issues]
    keys = {i["key"] for i in issues}
    for m in db.query("SELECT * FROM ipo_manual"):
        k = norm(m["name"])
        if k in keys:
            continue
        issues.append({"key": k, "name": m["name"], "board": m["board"], "open": _date(m["open_date"]),
                       "close": _date(m["close_date"]), "listing": _date(m["listing_date"]),
                       "price_low": m["price_low"], "price_high": m["price_high"], "lot": m["lot_size"],
                       "issue_size_cr": m["issue_size_cr"], "source": "you", "manual_id": m["id"]})
    ov = {o["ipo_key"]: o for o in db.query("SELECT * FROM ipo_overrides")}
    for iss in issues:
        o = ov.get(iss["key"])
        if not o:
            continue
        for f, col in (("gmp", "gmp"), ("qib", "qib"), ("nii", "nii"), ("retail", "retail"),
                       ("total_x", "total"), ("issue_size_cr", "issue_size_cr"), ("board", "board")):
            if o[col] is not None and o[col] != "":
                iss[f] = o[col]
        iss["overridden"] = True
    for iss in issues:
        iss["status"] = status_of(iss)
        p = iss.get("price_high")
        iss["gmp_pct"] = iss["gmp"] / p * 100 if iss.get("gmp") is not None and p else None
        iss["meter"] = confidence(iss)
    return issues


def status_of(iss):
    t = dt.date.today()
    o, c, l = iss.get("open"), iss.get("close"), iss.get("listing")
    if l and t >= l:
        return "listed"
    if o and c:
        if t < o:
            return "upcoming"
        if t <= c:
            return "open"
        return "closed"
    return {"open": "open", "upcoming": "upcoming", "closed": "closed"}.get(iss.get("status_hint"), "open")


# ---------------------------------------------------------------- the meter
def to_score(g):
    return 100.0 / (1.0 + math.exp(-g / 12.0))


def band(score):
    if score >= 73:
        return "Strong"
    if score >= 55:
        return "Moderate"
    if score >= 40:
        return "Weak"
    return "Avoid"


def confidence(iss):
    gmp_pct, qib = iss.get("gmp_pct"), iss.get("qib")
    if iss.get("status") == "upcoming" and not gmp_pct and iss.get("total_x") is None:
        return None                                # grey market hasn't started quoting yet
    if iss.get("board") == "sme":
        if gmp_pct is None:
            return None
        g = max(SME_LO, min(SME_HI, SME_SLOPE * gmp_pct))
        s = to_score(g)
        size = iss.get("issue_size_cr")
        if size is not None and size < SME_THIN_CR:
            action = "Apply, sell on listing day" if gmp_pct > 0 else "Skip (thin exit)"
        else:
            action = _action(s, None, sme=True)
        return {"expected": g, "score": s, "band": band(s), "action": action, "basis": "GMP only (SME)"}
    if gmp_pct is None and qib is None:
        return None
    model = W_BIAS + W_QIB * math.log1p(qib) if qib is not None else None
    if gmp_pct is not None and model is not None:
        g, basis = GMP_BLEND * gmp_pct + (1 - GMP_BLEND) * model, "GMP + QIB model"
    elif gmp_pct is not None:
        g, basis = gmp_pct, "GMP only"
    else:
        g, basis = model, "QIB model only"
    s = to_score(g)
    return {"expected": g, "score": s, "band": band(s), "action": _action(s, qib), "basis": basis}


def _action(score, qib, sme=False):
    if not sme and band(score) == "Strong" and qib is not None and qib >= 10:
        return "Apply (HNI + Retail)"
    if score >= 55:
        return "Apply (Retail)"
    if score >= 40:
        return "Neutral"
    return "Skip"


def gmp_history(key):
    return pd.DataFrame(db.query("SELECT date, gmp FROM ipo_gmp_history WHERE ipo_key=? ORDER BY date", (key,)))
