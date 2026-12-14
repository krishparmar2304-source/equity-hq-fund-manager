"""News headlines for your stocks from Google News (free, no key needed)."""
import datetime as dt
import os
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from urllib.parse import quote_plus

import pandas as pd
import requests

from . import db

DEMO = os.getenv("FM_DEMO") == "1"
HEADERS = {"User-Agent": "Mozilla/5.0 (EquityHQ Fund Manager)"}


def _clean_name(name):
    for w in [" Limited", " Ltd.", " Ltd", " (demo)", " Inc."]:
        name = name.replace(w, "")
    return name.strip()


def fetch(symbol, company_name, limit=12):
    """Download fresh headlines and store them. Returns number of new headlines."""
    if DEMO:
        items = [{"title": f"{company_name}: demo headline {i}", "link": f"https://example.com/{symbol}/{i}",
                  "source": "Demo News", "published": str(dt.datetime.now() - dt.timedelta(hours=i * 5))}
                 for i in range(5)]
    else:
        q = f'"{_clean_name(company_name)}" OR "{symbol}" share NSE'
        url = f"https://news.google.com/rss/search?q={quote_plus(q)}&hl=en-IN&gl=IN&ceid=IN:en"
        try:
            r = requests.get(url, headers=HEADERS, timeout=15)
            r.raise_for_status()
            root = ET.fromstring(r.content)
        except Exception:
            return 0
        items = []
        for it in root.iter("item"):
            title = (it.findtext("title") or "").strip()
            link = (it.findtext("link") or "").strip()
            src = it.find("source")
            pub = it.findtext("pubDate")
            try:
                pub = str(parsedate_to_datetime(pub).astimezone().replace(tzinfo=None)) if pub else None
            except Exception:
                pass
            if title and link:
                items.append({"title": title, "link": link, "source": src.text if src is not None else "",
                              "published": pub})
            if len(items) >= limit:
                break
    new = 0
    now = dt.datetime.now().isoformat()
    for it in items:
        before = db.query("SELECT 1 FROM news WHERE symbol=? AND link=?", (symbol, it["link"]))
        if not before:
            db.execute("INSERT OR IGNORE INTO news(symbol,title,link,source,published,fetched_at) VALUES(?,?,?,?,?,?)",
                       (symbol, it["title"], it["link"], it["source"], it["published"], now))
            new += 1
    return new


def last_fetch(symbol):
    r = db.query("SELECT MAX(fetched_at) AS t FROM news WHERE symbol=?", (symbol,))
    return dt.datetime.fromisoformat(r[0]["t"]) if r and r[0]["t"] else None


def headlines(symbols=None, days=30):
    since = str(dt.datetime.now() - dt.timedelta(days=days))
    rows = db.query("SELECT * FROM news WHERE COALESCE(published, fetched_at) >= ? ORDER BY COALESCE(published, fetched_at) DESC",
                    (since,))
    df = pd.DataFrame(rows, columns=["id", "symbol", "title", "link", "source", "published", "fetched_at"])
    if symbols is not None:
        df = df[df.symbol.isin(symbols)]
    return df


def prune(days=90):
    db.execute("DELETE FROM news WHERE fetched_at < ?", (str(dt.datetime.now() - dt.timedelta(days=days)),))
