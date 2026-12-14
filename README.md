# Equity HQ – Fund Manager

A self-hosted portfolio manager for Indian investors: stocks, mutual-fund SIPs, news, AI-assisted stock analysis and IPO tracking with a listing-gain confidence meter. It runs on your own computer, and your data stays in a local SQLite file.

This is the **Fund Manager mode** of the *Integrated Investing and Trading Platform for Indian Equities* project.

## Not hosted / regulatory note

- This is a **self-hosted personal tool** for education and record-keeping.
- It is **not registered with SEBI** as an investment adviser or research analyst.
- **Nothing in it is investment advice.** Scores, meters and suggested actions are informational only.
- It is **intentionally not deployed as a public website**. Each user runs it on their own computer.

![Dashboard](docs/screenshots/dashboard.png)
<sub>Screenshots use the built-in demo mode (made-up prices).</sub>

## Features

| Page | What it does |
|---|---|
| **Dashboard** | Portfolio value, unrealised / realised / today's P&L, XIRR, and the portfolio against the NIFTY 500 on matched cash flows (each purchase mirrored as an index purchase on the same day). Sector and market-cap mix, top gainers and losers, concentration warnings, upcoming reminders. |
| **Holdings** | Positions at average cost with live prices, day and overall P&L, weight, sector, size and next quarterly-results date. |
| **Tradebook** | Every buy, sell and bonus/split. Realised profit is booked against the running average cost at each sale and grouped by financial year. Dividend tracking. |
| **Importfolio** | Read a broker holdings or SIP screenshot with AI vision (rows are reviewed before saving), or import a Zerodha tradebook / template CSV with duplicate detection. |
| **SIPs** | SIPs valued from real NAV history (AMFI via mfapi.in), with instalments on holidays moved to the next NAV date, yearly step-ups, XIRR and due-date reminders. Lump-sum investments too. |
| **Portfolio News** | Headlines for held and watched stocks from Google News, refreshed automatically every 6 hours. |
| **Stock Analysis** | A chat with an AI acting as a long-term fund manager, given the investor's own position, fundamentals, returns, analyst consensus and recent headlines. Chats can be saved. |
| **Watchlist** | Stocks being followed, with your own buy and sell prices; hits appear on the dashboard. |
| **IPOs** | Open, upcoming and closed IPOs: dates, price band, lot, subscription by category (QIB / NII / Retail), grey-market premium (labelled unofficial), GMP history and the 0–100 confidence meter. Manual entry when a data source fails. |
| **IPO Allotment** | Applications and their status, registrar links (the PAN is never stored), and the meter's frozen score next to the actual listing gain. |
| **Notifications** | Upcoming results dates, SIP instalments, IPO dates, watchlist price hits and concentration warnings in one list. |
| **Usage** | Health check of the free data sources (Yahoo, mfapi.in, NSE, ipowatch.in, Google News) and how much each feature is used. |
| **Settings & Backup** | Gemini API key, database backup / restore, export everything to Excel. |

<p float="left">
  <img src="docs/screenshots/holdings.png" width="49%" />
  <img src="docs/screenshots/ipos.png" width="49%" />
</p>

The sidebar is grouped as in the project report (Overview, Portfolio, IPO, System) and the app uses the report's dark navy look: KPI cards, the portfolio-vs-index area chart, a sector donut, a market-cap bar, results-date tags on holdings and confidence bars on IPOs.

## IPO listing-gain confidence meter

The meter estimates the listing-day opening gain *g* (%) and maps it to a score from 0 to 100.

- **Main board:** model on institutional subscription, blended equally with the GMP (% of issue price)
  `m = −20.69 + 9.292 · ln(1 + QIB)`, `g = 0.5 · GMP + 0.5 · m` (either input alone if only one is available)
- **SME:** `g = 0.934 · GMP`, limited to −20% … +90%
- **Score:** `100 / (1 + e^(−g/12))` → Strong ≥ 73, Moderate 55–72, Weak 40–54, Avoid < 40

Suggested actions: HNI application when Strong and QIB ≥ 10×; retail application at score ≥ 55; neutral at 40–54; skip below 40. SME issues under ₹25 crore: *apply, sell on listing day* with positive GMP, otherwise *skip (thin exit)*.

## Tech stack

| Layer | Technology |
|---|---|
| UI and server | Python 3.10+, [Streamlit](https://streamlit.io) |
| Database | SQLite (single file, `data/fund_manager.db`) |
| Charts | Plotly |
| Prices, company info, results dates | Yahoo Finance via `yfinance` |
| Mutual-fund NAVs | mfapi.in (AMFI data) |
| News | Google News RSS |
| IPOs | NSE public API, ipowatch.in (GMP) |
| AI | Google Gemini API (`gemini-flash-latest`, falling back to `gemini-flash-lite-latest`) |

## Project structure

```
app.py               entry point and navigation
pages/               one file per page (dashboard, holdings, tradebook, ...)
fm/
  db.py              SQLite schema and helpers
  market.py          prices, history, company info, market-cap class
  portfolio.py       average-cost ledger, realised P&L, XIRR, benchmark mirror
  mf.py              NAV history and SIP valuation
  news.py            Google News headlines
  ai.py              Gemini chat and screenshot reading
  ipo.py             IPO feed, GMP, confidence meter
  notify.py          reminders for the Notifications page
  ui.py, cached.py   theme, formatting and caching helpers
assets/brand.svg     sidebar brand card
setup.bat, start.bat Windows one-click setup and start
demo.bat             run with made-up data in a separate database
```

## Getting started

**Windows:** install [Python](https://www.python.org/downloads/) (tick *Add python.exe to PATH*), then double-click `setup.bat` once and `start.bat` every time. See `START HERE.txt` for a step-by-step guide.

**Any OS:**

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501. For AI features, add a free Gemini key from <https://aistudio.google.com/apikey> on the Settings page.

Demo mode with made-up data: set `FM_DEMO=1` (and optionally `FM_DB=data/demo.db`) before starting.

## Limitations

- Free data sources can change or block automated requests; the IPO page allows manual entry of GMP and subscription when that happens.
- GMP is unofficial. Results dates are estimates. Market-cap classes use approximate SEBI cut-offs.
- Realised profit uses average cost, not lot-wise FIFO, so it is not a tax report.

## Disclaimer

For personal tracking and education only. Not investment advice.
