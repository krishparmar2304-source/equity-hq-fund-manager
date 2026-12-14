"""Cached versions of slow calls (internet). Pages call st.cache_data.clear() after saving changes."""
import datetime as dt

import streamlit as st

from . import portfolio, market


@st.cache_data(ttl=300, show_spinner="Fetching live prices…")
def _holdings():
    return portfolio.holdings(), dt.datetime.now()


def holdings():
    return _holdings()[0]


def holdings_time():
    """When the prices on screen were fetched (for 'Last refreshed 2m ago')."""
    return _holdings()[1]


def refresh_prices():
    _holdings.clear()
    quotes.clear()


@st.cache_data(ttl=900, show_spinner="Building portfolio history…")
def value_history(benchmark):
    return portfolio.value_history(benchmark)


@st.cache_data(ttl=900, show_spinner=False)
def benchmark_xirr(benchmark):
    return portfolio.benchmark_xirr(portfolio.load_txns(), benchmark)


@st.cache_data(ttl=300, show_spinner=False)
def quotes(symbols: tuple):
    return market.get_quotes(list(symbols))


@st.cache_data(ttl=3600, show_spinner="Loading company data…")
def info(symbol):
    return market.get_info(symbol)


@st.cache_data(ttl=3600, show_spinner=False)
def history(symbols: tuple, start):
    return market.get_history(list(symbols), start)
