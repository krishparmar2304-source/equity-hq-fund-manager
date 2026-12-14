"""Market data: live prices, price history, company info (all from Yahoo Finance, free).

NSE symbols are written plainly (TCS, RELIANCE). We add ".NS" for Yahoo.
For a BSE-only stock, type its code with ".BO" (e.g. 543320.BO).

Set the environment variable FM_DEMO=1 to use made-up offline prices (for testing).
"""
import datetime as dt
import hashlib
import math
import os

import numpy as np
import pandas as pd

from . import db

DEMO = os.getenv("FM_DEMO") == "1"

BENCHMARKS = {"NIFTY 500": "^CRSLDX", "NIFTY 50": "^NSEI", "SENSEX": "^BSESN"}

# Approximate SEBI-style market-cap cut-offs in rupees (they change every 6 months).
LARGE_CAP_MIN = 1_00_000 * 1e7   # ~₹1,00,000 crore
MID_CAP_MIN = 33_000 * 1e7       # ~₹33,000 crore


def clean_symbol(s: str) -> str:
    s = (s or "").strip().upper().replace(" ", "")
    if s.endswith(".NS"):
        s = s[:-3]
    return s


def yahoo_ticker(symbol: str) -> str:
    symbol = clean_symbol(symbol)
    if symbol.startswith("^") or symbol.endswith(".BO") or symbol.endswith(".NS"):
        return symbol
    return symbol + ".NS"


# ---------------------------------------------------------------- demo data
def _seed(sym):
    return int(hashlib.md5(sym.encode()).hexdigest()[:8], 16)


def _demo_history(sym, start, end):
    rng = np.random.default_rng(_seed(sym))
    days = pd.bdate_range(dt.date(2018, 1, 1), dt.date.today())
    base = 18000.0 if sym.startswith("^") else float(rng.integers(100, 4000))
    drift = 0.0004 if sym.startswith("^") else rng.normal(0.0005, 0.0004)
    vol = 0.009 if sym.startswith("^") else 0.017
    rets = rng.normal(drift, vol, len(days))
    prices = base * np.exp(np.cumsum(rets))
    s = pd.Series(prices, index=days)
    return s[(s.index >= pd.Timestamp(start)) & (s.index <= pd.Timestamp(end))]


# ---------------------------------------------------------------- prices
def get_history(symbols, start, end=None) -> pd.DataFrame:
    """Daily closing prices. Columns = our symbols, index = dates."""
    symbols = list(dict.fromkeys(symbols))
    if not symbols:
        return pd.DataFrame()
    end = end or (dt.date.today() + dt.timedelta(days=1))
    if DEMO:
        return pd.DataFrame({s: _demo_history(yahoo_ticker(s), start, end) for s in symbols})
    import yfinance as yf
    tickers = [yahoo_ticker(s) for s in symbols]
    try:
        raw = yf.download(tickers, start=str(start), end=str(end), progress=False,
                          auto_adjust=False, group_by="column", threads=True)
    except Exception:
        return pd.DataFrame()
    if raw is None or raw.empty:
        return pd.DataFrame()
    close = raw["Close"] if "Close" in raw.columns.get_level_values(0) else raw
    if isinstance(close, pd.Series):
        close = close.to_frame(tickers[0])
    out = pd.DataFrame(index=close.index)
    for s, t in zip(symbols, tickers):
        if t in close.columns:
            out[s] = close[t]
    out.index = pd.to_datetime(out.index).tz_localize(None)
    return out.ffill()


def get_quotes(symbols) -> pd.DataFrame:
    """Latest price and previous close for each symbol.

    Returns columns: symbol, price, prev_close, day_change_pct."""
    symbols = [s for s in dict.fromkeys(symbols) if s]
    if not symbols:
        return pd.DataFrame(columns=["symbol", "price", "prev_close", "day_change_pct"])
    hist = get_history(symbols, dt.date.today() - dt.timedelta(days=12))
    rows = []
    for s in symbols:
        price = prev = None
        if s in hist.columns:
            col = hist[s].dropna()
            if len(col) >= 1:
                price = float(col.iloc[-1])
            if len(col) >= 2:
                prev = float(col.iloc[-2])
        rows.append({
            "symbol": s, "price": price, "prev_close": prev,
            "day_change_pct": (price / prev - 1) * 100 if price and prev else None,
        })
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- company info
def cap_class(market_cap):
    if not market_cap or (isinstance(market_cap, float) and math.isnan(market_cap)):
        return "Unknown"
    if market_cap >= LARGE_CAP_MIN:
        return "Large"
    if market_cap >= MID_CAP_MIN:
        return "Mid"
    return "Small"


def _fetch_info(symbol):
    if DEMO:
        rng = np.random.default_rng(_seed(symbol))
        sectors = ["Technology", "Financial Services", "Consumer Defensive", "Industrials",
                   "Healthcare", "Energy", "Basic Materials", "Consumer Cyclical"]
        mc = float(rng.choice([2e12, 6e11, 1.5e11, 4e12, 9e11]))
        return {"longName": f"{symbol.title()} Ltd (demo)", "sector": str(rng.choice(sectors)),
                "industry": "Demo industry", "marketCap": mc,
                "trailingPE": float(rng.uniform(10, 60)), "priceToBook": float(rng.uniform(1, 12)),
                "returnOnEquity": float(rng.uniform(0.05, 0.35)), "debtToEquity": float(rng.uniform(0, 120)),
                "profitMargins": float(rng.uniform(0.03, 0.25)), "revenueGrowth": float(rng.uniform(-0.05, 0.3)),
                "earningsGrowth": float(rng.uniform(-0.1, 0.4)), "dividendYield": float(rng.uniform(0, 3)),
                "fiftyTwoWeekHigh": 1000.0, "fiftyTwoWeekLow": 600.0,
                "recommendationKey": "buy", "targetMeanPrice": 1100.0, "numberOfAnalystOpinions": 12,
                "longBusinessSummary": "Demo company used for offline testing."}
    import yfinance as yf
    try:
        return yf.Ticker(yahoo_ticker(symbol)).info or {}
    except Exception:
        return {}


def get_info(symbol) -> dict:
    """Full Yahoo 'info' dictionary (fundamentals, analyst view...)."""
    return _fetch_info(clean_symbol(symbol))


def _fetch_results_date(symbol):
    if DEMO:
        return str(dt.date.today() + dt.timedelta(days=_seed(symbol) % 60))
    import yfinance as yf
    try:
        cal = yf.Ticker(yahoo_ticker(symbol)).calendar
        dates = cal.get("Earnings Date") if isinstance(cal, dict) else None
        if dates:
            d = dates[0]
            return str(d if isinstance(d, dt.date) else pd.Timestamp(d).date())
    except Exception:
        pass
    return None


def get_meta(symbols, max_age_days=3):
    """Name, sector, market-cap class and next results date, cached in the database."""
    out = {}
    now = dt.datetime.now()
    for s in symbols:
        rows = db.query("SELECT * FROM symbol_meta WHERE symbol=?", (s,))
        fresh = False
        if rows:
            try:
                fresh = now - dt.datetime.fromisoformat(rows[0]["updated_at"]) < dt.timedelta(days=max_age_days)
            except Exception:
                fresh = False
            # a passed results date needs refreshing
            rd = rows[0].get("results_date")
            if rd and rd < str(dt.date.today()):
                fresh = False
        if not fresh:
            info = _fetch_info(s)
            if info or not rows:
                mc = info.get("marketCap")
                db.execute(
                    "INSERT OR REPLACE INTO symbol_meta(symbol,name,sector,industry,market_cap,cap_class,results_date,updated_at)"
                    " VALUES(?,?,?,?,?,?,?,?)",
                    (s, info.get("longName") or info.get("shortName") or s, info.get("sector") or "Unknown",
                     info.get("industry") or "", mc, cap_class(mc), _fetch_results_date(s), now.isoformat()),
                )
            rows = db.query("SELECT * FROM symbol_meta WHERE symbol=?", (s,))
        out[s] = rows[0]
    return out


def symbol_exists(symbol) -> bool:
    q = get_quotes([clean_symbol(symbol)])
    return bool(len(q)) and q.iloc[0]["price"] is not None
