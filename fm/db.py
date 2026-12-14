"""Database: one SQLite file (data/fund_manager.db) holds everything you enter.

You never need to open this file yourself. Back it up from the Settings page.
"""
import os
import sqlite3
from contextlib import contextmanager

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.getenv("FM_DB") or os.path.join(DATA_DIR, "fund_manager.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS txns (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,              -- YYYY-MM-DD
    symbol TEXT NOT NULL,            -- e.g. TCS (NSE) or 500325.BO
    side TEXT NOT NULL,              -- BUY, SELL or BONUS
    qty REAL NOT NULL,
    price REAL NOT NULL,
    charges REAL NOT NULL DEFAULT 0,
    note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS dividends (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    date TEXT NOT NULL,
    symbol TEXT NOT NULL,
    amount REAL NOT NULL,
    note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS symbol_meta (
    symbol TEXT PRIMARY KEY,
    name TEXT, sector TEXT, industry TEXT,
    market_cap REAL, cap_class TEXT,
    results_date TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS sips (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scheme_code TEXT NOT NULL,
    scheme_name TEXT NOT NULL,
    amount REAL NOT NULL,
    sip_day INTEGER NOT NULL,        -- day of month 1..28
    start_date TEXT NOT NULL,
    end_date TEXT,                   -- NULL = still running
    stepup_pct REAL NOT NULL DEFAULT 0,
    note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS mf_lumpsum (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scheme_code TEXT NOT NULL,
    scheme_name TEXT NOT NULL,
    date TEXT NOT NULL,
    amount REAL NOT NULL,
    note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS nav_cache (
    scheme_code TEXT PRIMARY KEY,
    scheme_name TEXT,
    json TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS news (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    title TEXT NOT NULL,
    link TEXT NOT NULL,
    source TEXT,
    published TEXT,
    fetched_at TEXT NOT NULL,
    UNIQUE(symbol, link)
);
CREATE TABLE IF NOT EXISTS analysis_chats (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    symbol TEXT NOT NULL,
    created_at TEXT NOT NULL,
    messages TEXT NOT NULL           -- JSON list of {role, content}
);
CREATE TABLE IF NOT EXISTS ipo_cache (
    key TEXT PRIMARY KEY,            -- 'feed'
    json TEXT NOT NULL,
    fetched_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS ipo_overrides (
    ipo_key TEXT PRIMARY KEY,        -- normalised IPO name
    gmp REAL, qib REAL, nii REAL, retail REAL, total REAL,
    issue_size_cr REAL, board TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS ipo_manual (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, board TEXT NOT NULL,
    open_date TEXT, close_date TEXT, listing_date TEXT,
    price_low REAL, price_high REAL, lot_size INTEGER,
    issue_size_cr REAL
);
CREATE TABLE IF NOT EXISTS ipo_gmp_history (
    ipo_key TEXT NOT NULL,
    date TEXT NOT NULL,
    gmp REAL NOT NULL,
    PRIMARY KEY (ipo_key, date)
);
CREATE TABLE IF NOT EXISTS ipo_watch (
    ipo_key TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    open_date TEXT, close_date TEXT,
    added_at TEXT
);
CREATE TABLE IF NOT EXISTS ipo_applications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    board TEXT DEFAULT 'main',
    registrar TEXT DEFAULT '',
    applied_on TEXT,
    category TEXT DEFAULT 'Retail',
    lots INTEGER DEFAULT 1,
    amount REAL DEFAULT 0,
    issue_price REAL,
    status TEXT DEFAULT 'Pending',   -- Pending / Allotted / Not allotted
    shares_allotted INTEGER DEFAULT 0,
    listing_open REAL,
    score_at_allotment REAL,
    band_at_allotment TEXT,
    note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS watchlist (
    symbol TEXT PRIMARY KEY,
    target_buy REAL,
    target_sell REAL,
    note TEXT DEFAULT '',
    added_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT
);
"""


def _connect():
    os.makedirs(DATA_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


@contextmanager
def get_conn():
    conn = _connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db():
    with get_conn() as c:
        c.executescript(SCHEMA)


def query(sql, params=()):
    with get_conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


def execute(sql, params=()):
    with get_conn() as c:
        cur = c.execute(sql, params)
        return cur.lastrowid


def get_setting(key, default=None):
    rows = query("SELECT value FROM settings WHERE key=?", (key,))
    return rows[0]["value"] if rows and rows[0]["value"] not in (None, "") else default


def set_setting(key, value):
    execute(
        "INSERT INTO settings(key, value) VALUES(?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )
