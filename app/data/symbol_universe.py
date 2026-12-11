"""Curated Yahoo Finance symbols verified by recent daily history responses."""

import streamlit as st

from app.data.providers.base import IndexInstrument, Instrument


_COMPANIES = (
    ("Reliance Industries", "RELIANCE"),
    ("Tata Consultancy Services", "TCS"),
    ("Infosys", "INFY"),
    ("HDFC Bank", "HDFCBANK"),
    ("ICICI Bank", "ICICIBANK"),
    ("State Bank of India", "SBIN"),
    ("Larsen & Toubro", "LT"),
    ("ITC", "ITC"),
    ("Bharti Airtel", "BHARTIARTL"),
)

_INDICES = (
    ("NIFTY 50", "NSE", "^NSEI"),
    ("SENSEX", "BSE", "^BSESN"),
    ("INDIA VIX", "NSE", "^INDIAVIX"),
)


@st.cache_data(ttl=86400, show_spinner=False)
def load_instrument_directory() -> tuple[Instrument, ...]:
    """Load the small local directory; no provider request is made."""
    instruments = []
    for company_name, symbol in _COMPANIES:
        instruments.extend(
            (
                Instrument(
                    company_name=company_name,
                    exchange="NSE",
                    instrument_type="Equity",
                    yahoo_symbol=f"{symbol}.NS",
                ),
                Instrument(
                    company_name=company_name,
                    exchange="BSE",
                    instrument_type="Equity",
                    yahoo_symbol=f"{symbol}.BO",
                    alpha_vantage_symbol=(
                        f"{symbol}.BSE" if symbol == "RELIANCE" else None
                    ),
                ),
            )
        )
    return tuple(instruments)


@st.cache_data(ttl=86400, show_spinner=False)
def load_index_directory() -> tuple[IndexInstrument, ...]:
    """Load the fixed set of supported Indian market indices."""
    return tuple(
        IndexInstrument(
            name=name,
            exchange=exchange,
            instrument_type="Index",
            yahoo_symbol=yahoo_symbol,
        )
        for name, exchange, yahoo_symbol in _INDICES
    )
