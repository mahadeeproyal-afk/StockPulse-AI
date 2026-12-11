"""Yahoo Finance historical-data retrieval for approved Indian indices."""

from dataclasses import replace
from datetime import date, datetime

import pandas as pd
import streamlit as st

from app.data.market_data import (
    APPROVED_INDEX_SYMBOLS,
    INDIAN_STANDARD_TIME,
    _clean_history,
    _is_sufficiently_fresh,
)
from app.data.providers.base import (
    HistoricalData,
    InvalidTickerError,
    MarketDataError,
)
from app.data.providers.yahoo_provider import YahooFinanceProvider


def normalize_index_symbol(symbol: str) -> str:
    if not isinstance(symbol, str) or not symbol.strip():
        raise InvalidTickerError("Enter an index symbol.")

    normalized = symbol.strip().upper()
    if normalized not in APPROVED_INDEX_SYMBOLS:
        raise InvalidTickerError(
            "Unsupported index symbol. Use ^NSEI, ^BSESN or ^INDIAVIX."
        )
    return normalized


@st.cache_data(ttl=900, show_spinner=False)
def fetch_index_history(
    symbol: str,
    start_date: date,
    end_date: date,
) -> HistoricalData:
    """Fetch one approved index history without mixing providers or prices."""
    ticker = normalize_index_symbol(symbol)
    if start_date > end_date:
        raise ValueError("The start date must be on or before the end date.")

    provider = YahooFinanceProvider()
    try:
        raw_data = provider.fetch_history(ticker, start_date, end_date)
    except (MarketDataError, InvalidTickerError):
        raise
    except Exception as exc:
        raise MarketDataError(
            "Could not retrieve historical index data from Yahoo Finance."
        ) from exc

    if not isinstance(raw_data, pd.DataFrame):
        raise MarketDataError("The index-data provider returned an invalid response.")
    if raw_data.empty:
        cleaned = pd.DataFrame(
            columns=("Open", "High", "Low", "Close", "Volume")
        )
    else:
        index_data = raw_data.copy()
        if "Volume" not in index_data:
            index_data["Volume"] = pd.Series(pd.NA, index=index_data.index)
        cleaned = _clean_history(index_data)

    result = HistoricalData(
        frame=cleaned,
        retrieved_at=datetime.now(INDIAN_STANDARD_TIME),
        provider_name=provider.name,
        provider_symbol=ticker,
        adjustment_method=provider.adjustment_method,
    )
    if cleaned.empty:
        return replace(
            result,
            fallback_reason="Yahoo Finance returned no index data for this range.",
        )
    if not _is_sufficiently_fresh(cleaned, end_date):
        return replace(
            result,
            coverage_note=(
                "Yahoo Finance history is more than seven days behind the selected "
                "end date. The result is shown as historical, not current."
            ),
        )
    return result
