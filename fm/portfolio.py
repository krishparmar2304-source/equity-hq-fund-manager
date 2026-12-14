"""Portfolio maths: holdings at average cost, realised profit, XIRR, benchmark comparison."""
import datetime as dt

import numpy as np
import pandas as pd

from . import db, market


# ---------------------------------------------------------------- transactions
def load_txns() -> pd.DataFrame:
    rows = db.query("SELECT * FROM txns ORDER BY date, id")
    df = pd.DataFrame(rows, columns=["id", "date", "symbol", "side", "qty", "price", "charges", "note"])
    if not df.empty:
        df["date"] = pd.to_datetime(df["date"])
    return df


def add_txn(date, symbol, side, qty, price, charges=0.0, note=""):
    return db.execute(
        "INSERT INTO txns(date,symbol,side,qty,price,charges,note) VALUES(?,?,?,?,?,?,?)",
        (str(date), market.clean_symbol(symbol), side, float(qty), float(price), float(charges or 0), note or ""),
    )


def delete_txn(txn_id):
    db.execute("DELETE FROM txns WHERE id=?", (int(txn_id),))


def check_sell(symbol, qty, on_date):
    """Return the quantity held on a date, to stop selling more than you own."""
    df = load_txns()
    if df.empty:
        return 0.0
    df = df[(df.symbol == symbol) & (df.date <= pd.Timestamp(on_date))]
    held = 0.0
    for _, r in df.iterrows():
        held += r.qty if r.side in ("BUY", "BONUS") else -r.qty
    return held


# ---------------------------------------------------------------- average cost engine
def run_ledger(df: pd.DataFrame):
    """Walk through every transaction in date order.

    Returns (positions, realised_rows):
      positions: {symbol: {"qty", "cost"}}   cost = total cost of shares still held
      realised_rows: one row per sale with profit booked against the running average cost.
    """
    pos = {}
    realised = []
    for _, r in df.sort_values(["date", "id"]).iterrows():
        p = pos.setdefault(r.symbol, {"qty": 0.0, "cost": 0.0})
        if r.side == "BUY":
            p["qty"] += r.qty
            p["cost"] += r.qty * r.price + r.charges
        elif r.side == "BONUS":          # bonus / split: more shares, same total cost
            p["qty"] += r.qty
        elif r.side == "SELL":
            if p["qty"] <= 0:
                continue
            q = min(r.qty, p["qty"])
            avg = p["cost"] / p["qty"]
            pnl = (r.price - avg) * q - r.charges
            realised.append({"date": r.date, "symbol": r.symbol, "qty": q, "sell_price": r.price,
                             "avg_cost": avg, "charges": r.charges, "realised_pnl": pnl,
                             "return_pct": (r.price / avg - 1) * 100 if avg else None})
            p["cost"] -= avg * q
            p["qty"] -= q
            if p["qty"] < 1e-9:
                p["qty"], p["cost"] = 0.0, 0.0
    return pos, pd.DataFrame(realised)


def holdings() -> pd.DataFrame:
    """Current holdings with live prices and P&L."""
    df = load_txns()
    if df.empty:
        return pd.DataFrame()
    pos, _ = run_ledger(df)
    rows = [{"symbol": s, "qty": p["qty"], "invested": p["cost"], "avg_cost": p["cost"] / p["qty"]}
            for s, p in pos.items() if p["qty"] > 1e-9]
    if not rows:
        return pd.DataFrame()
    h = pd.DataFrame(rows)
    q = market.get_quotes(h.symbol.tolist())
    h = h.merge(q, on="symbol", how="left")
    h["price"] = h["price"].fillna(h["avg_cost"])         # if no live price, show at cost
    h["value"] = h["qty"] * h["price"]
    h["pnl"] = h["value"] - h["invested"]
    h["pnl_pct"] = h["pnl"] / h["invested"] * 100
    h["day_pnl"] = (h["price"] - h["prev_close"]).fillna(0) * h["qty"]
    meta = market.get_meta(h.symbol.tolist())
    h["name"] = h.symbol.map(lambda s: meta[s]["name"])
    h["sector"] = h.symbol.map(lambda s: meta[s]["sector"])
    h["cap_class"] = h.symbol.map(lambda s: meta[s]["cap_class"])
    h["results_date"] = h.symbol.map(lambda s: meta[s]["results_date"])
    total = h["value"].sum()
    h["weight_pct"] = h["value"] / total * 100 if total else 0
    first = df.groupby("symbol")["date"].min()
    h["first_buy"] = h.symbol.map(first)
    return h.sort_values("value", ascending=False).reset_index(drop=True)


def realised() -> pd.DataFrame:
    df = load_txns()
    if df.empty:
        return pd.DataFrame()
    return run_ledger(df)[1]


def dividends() -> pd.DataFrame:
    return pd.DataFrame(db.query("SELECT * FROM dividends ORDER BY date DESC"),
                        columns=["id", "date", "symbol", "amount", "note"])


# ---------------------------------------------------------------- XIRR
def xirr(cashflows):
    """cashflows: list of (date, amount); money paid in is negative, money out/value positive.
    Returns annualised return in % or None."""
    cfs = [(pd.Timestamp(d), float(a)) for d, a in cashflows if a]
    if len(cfs) < 2 or not any(a > 0 for _, a in cfs) or not any(a < 0 for _, a in cfs):
        return None
    t0 = min(d for d, _ in cfs)
    years = np.array([(d - t0).days / 365.0 for d, _ in cfs])
    amts = np.array([a for _, a in cfs])
    if years.max() < 1 / 365:
        return None

    def npv(r):
        return np.sum(amts / (1 + r) ** years)

    lo, hi = -0.9999, 10.0
    f_lo, f_hi = npv(lo), npv(hi)
    if np.sign(f_lo) == np.sign(f_hi):
        return None
    for _ in range(200):
        mid = (lo + hi) / 2
        f_mid = npv(mid)
        if abs(f_mid) < 1e-6:
            break
        if np.sign(f_mid) == np.sign(f_lo):
            lo, f_lo = mid, f_mid
        else:
            hi = mid
    return mid * 100


def portfolio_cashflows(df, current_value, divs=None):
    flows = []
    for _, r in df.iterrows():
        if r.side == "BUY":
            flows.append((r.date, -(r.qty * r.price + r.charges)))
        elif r.side == "SELL":
            flows.append((r.date, r.qty * r.price - r.charges))
    if divs is not None and not divs.empty:
        for _, d in divs.iterrows():
            flows.append((d["date"], d["amount"]))
    flows.append((pd.Timestamp(dt.date.today()), current_value))
    return flows


# ---------------------------------------------------------------- history and benchmark
def value_history(benchmark="NIFTY 500"):
    """Daily portfolio value vs money invested vs the same cash flows put into an index.

    Each purchase is mirrored as an index purchase on the same day; each sale takes the same
    rupee amount out of the index (as in the project report)."""
    df = load_txns()
    if df.empty:
        return pd.DataFrame(), None
    start = df.date.min().date()
    bticker = market.BENCHMARKS.get(benchmark, "^CRSLDX")
    symbols = df.symbol.unique().tolist()
    px = market.get_history(symbols + [bticker], start - dt.timedelta(days=7))
    if px.empty or bticker not in px.columns:
        return pd.DataFrame(), None
    px = px[px.index >= pd.Timestamp(start)].ffill()
    days = px.index

    qty = pd.DataFrame(0.0, index=days, columns=symbols)
    invested = pd.Series(0.0, index=days)
    idx_units = pd.Series(0.0, index=days)
    bench = px[bticker]

    units = 0.0
    net_in = 0.0
    for _, r in df.sort_values(["date", "id"]).iterrows():
        on = days[days >= r.date]
        if len(on) == 0:
            continue
        d0 = on[0]
        b_price = bench.loc[d0]
        if r.side in ("BUY", "BONUS"):
            qty.loc[d0:, r.symbol] += r.qty
        else:
            qty.loc[d0:, r.symbol] -= r.qty
        if r.side == "BUY":
            amt = r.qty * r.price + r.charges
            net_in += amt
            units += amt / b_price
        elif r.side == "SELL":
            amt = r.qty * r.price - r.charges
            net_in -= amt
            units = max(0.0, units - amt / b_price)
        invested.loc[d0:] = net_in
        idx_units.loc[d0:] = units

    stock_px = px[symbols].fillna(0)
    value = (qty.clip(lower=0) * stock_px).sum(axis=1)
    out = pd.DataFrame({"Portfolio value": value, "Net invested": invested,
                        f"Same money in {benchmark}": idx_units * bench})
    return out, bticker


def benchmark_xirr(df, benchmark="NIFTY 500"):
    """XIRR the same cash flows would have earned in the index."""
    hist, bticker = value_history(benchmark)
    if hist.empty:
        return None
    flows = []
    for _, r in df.iterrows():
        if r.side == "BUY":
            flows.append((r.date, -(r.qty * r.price + r.charges)))
        elif r.side == "SELL":
            flows.append((r.date, r.qty * r.price - r.charges))
    flows.append((hist.index[-1], hist.iloc[-1, 2]))
    return xirr(flows)
