"""Historical market data retrieval and validation."""

import re
from datetime import date, datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from app.data.providers.alpha_vantage_provider import AlphaVantageProvider
from app.data.providers.base import (
    HistoricalData,
    InvalidTickerError,
    MarketDataError,
    MarketDataProvider,
)
from app.data.providers.yahoo_provider import YahooFinanceProvider


INDIAN_STANDARD_TIME = timezone(timedelta(hours=5, minutes=30), name="IST")
TICKER_PATTERN = re.compile(r"^[A-Z0-9^=_&.-]{1,32}$")
REQUIRED_COLUMNS = ("Open", "High", "Low", "Close", "Volume")
APPROVED_INDEX_SYMBOLS = frozenset(("^NSEI", "^BSESN", "^INDIAVIX"))


def normalize_ticker(symbol: str) -> str:
    """Return a trimmed uppercase Indian-exchange provider symbol."""
    if not isinstance(symbol, str) or not symbol.strip():
        raise InvalidTickerError("Enter a ticker symbol.")

    normalized = symbol.strip().upper()
    if not TICKER_PATTERN.fullmatch(normalized):
        raise InvalidTickerError(
            "Ticker contains unsupported characters. Use a provider symbol such as "
            "RELIANCE.NS or RELIANCE.BO."
        )
    if normalized in APPROVED_INDEX_SYMBOLS:
        return normalized
    if not normalized.endswith((".NS", ".BO", ".BSE")):
        raise InvalidTickerError(
            "Use an NSE ticker ending in .NS, a BSE ticker ending in .BO, or a "
            "mapped Alpha Vantage BSE ticker ending in .BSE."
        )
    return normalized


def _clean_history(raw_data: pd.DataFrame) -> pd.DataFrame:
    if not isinstance(raw_data, pd.DataFrame):
        raise MarketDataError("The market-data provider returned an invalid response.")

    if raw_data.empty:
        return pd.DataFrame(columns=REQUIRED_COLUMNS)

    missing_columns = [column for column in REQUIRED_COLUMNS if column not in raw_data]
    if missing_columns:
        raise MarketDataError(
            "Market data is missing required columns: "
            + ", ".join(missing_columns)
        )

    data = raw_data.loc[:, REQUIRED_COLUMNS].copy()
    data.index = pd.to_datetime(data.index, errors="coerce")
    data = data.loc[~data.index.isna()].sort_index(kind="stable")
    data = data.loc[~data.index.normalize().duplicated(keep="last")]

    for column in REQUIRED_COLUMNS:
        data[column] = pd.to_numeric(data[column], errors="coerce")
        data[column] = data[column].replace(
            [float("inf"), float("-inf")], pd.NA
        )

    price_columns = ("Open", "High", "Low", "Close")
    valid_prices = data.loc[:, price_columns].notna().all(axis=1)
    valid_prices &= data.loc[:, price_columns].gt(0).all(axis=1)
    highest_component = data[["Open", "Low", "Close"]].max(axis=1)
    lowest_component = data[["Open", "High", "Close"]].min(axis=1)
    valid_ohlc = data["High"].ge(highest_component) & data["Low"].le(
        lowest_component
    )
    data = data.loc[valid_prices & valid_ohlc]
    data.loc[data["Volume"] < 0, "Volume"] = pd.NA
    return data


@st.cache_data(ttl=900, show_spinner=False)
def fetch_historical_data(
    symbol: str,
    start_date: date,
    end_date: date,
    provider_name: str = "Automatic",
    alpha_vantage_symbol: str | None = None,
    alpha_api_key: str = "",
) -> HistoricalData:
    """Fetch and validate one provider's daily history without mixing sources."""
    ticker = normalize_ticker(symbol)
    if start_date > end_date:
        raise ValueError("The start date must be on or before the end date.")

    if provider_name == "Alpha Vantage":
        if not alpha_api_key:
            raise MarketDataError(
                "Alpha Vantage is unavailable until an API key is configured."
            )
        alpha_ticker = alpha_vantage_symbol or ticker
        provider = AlphaVantageProvider(alpha_api_key)
        return _fetch_from_provider(provider, alpha_ticker, start_date, end_date)

    if provider_name not in ("Automatic", "Yahoo Finance"):
        raise MarketDataError(f"Unsupported data provider: {provider_name}.")

    yahoo_provider = YahooFinanceProvider()
    try:
        yahoo_result = _fetch_from_provider(
            yahoo_provider, ticker, start_date, end_date
        )
    except MarketDataError as exc:
        fallback_reason = str(exc)
        yahoo_result = None
    else:
        fallback_reason = (
            "Yahoo Finance returned no data for this range."
            if yahoo_result.frame.empty
            else "Yahoo Finance data was older than the selected range's recent cutoff."
        )
        is_fresh = _is_sufficiently_fresh(yahoo_result.frame, end_date)
        if provider_name == "Yahoo Finance":
            if not is_fresh and not yahoo_result.frame.empty:
                return _with_note(
                    yahoo_result,
                    "Yahoo Finance history is more than seven days behind the selected "
                    "end date. The result is shown as historical, not current.",
                )
            return yahoo_result
        if is_fresh:
            return yahoo_result
        if not alpha_api_key or not alpha_vantage_symbol:
            if not yahoo_result.frame.empty:
                return _with_note(
                    yahoo_result,
                    "Yahoo Finance history is more than seven days behind the selected "
                    "end date. No compatible fallback is configured.",
                )
            return yahoo_result

    if provider_name == "Yahoo Finance":
        raise MarketDataError(fallback_reason)

    if alpha_api_key and alpha_vantage_symbol:
        try:
            alpha_result = _fetch_from_provider(
                AlphaVantageProvider(alpha_api_key),
                alpha_vantage_symbol,
                start_date,
                end_date,
            )
        except MarketDataError as exc:
            if yahoo_result is not None and not yahoo_result.frame.empty:
                return _with_note(
                    yahoo_result,
                    f"Automatic fallback to Alpha Vantage failed: {exc}",
                )
            raise

        if not alpha_result.frame.empty:
            return _with_note(alpha_result, fallback_reason)
        if yahoo_result is not None:
            return _with_note(
                yahoo_result,
                "Alpha Vantage also returned no data; showing the Yahoo Finance "
                "response without combining providers.",
            )
        return alpha_result

    if yahoo_result is None:
        raise MarketDataError(fallback_reason)
    return yahoo_result


def _fetch_from_provider(
    provider: MarketDataProvider, symbol: str, start_date: date, end_date: date
) -> HistoricalData:
    raw_data = provider.fetch_history(symbol, start_date, end_date)
    cleaned_data = _clean_history(raw_data)
    coverage_note = None
    if provider.name == "Alpha Vantage" and not cleaned_data.empty:
        if cleaned_data.index[0].date() > start_date:
            coverage_note = (
                "Alpha Vantage's free daily endpoint returns at most the latest "
                "100 sessions, so this selected range may be partial."
            )
    return HistoricalData(
        frame=cleaned_data,
        retrieved_at=datetime.now(INDIAN_STANDARD_TIME),
        provider_name=provider.name,
        provider_symbol=symbol,
        adjustment_method=provider.adjustment_method,
        coverage_note=coverage_note,
    )


def _is_sufficiently_fresh(frame: pd.DataFrame, end_date: date) -> bool:
    if frame.empty:
        return False
    expected_last_date = min(end_date, datetime.now(INDIAN_STANDARD_TIME).date())
    return frame.index[-1].date() >= expected_last_date - timedelta(days=7)


def _with_note(history: HistoricalData, note: str) -> HistoricalData:
    return HistoricalData(
        frame=history.frame,
        retrieved_at=history.retrieved_at,
        provider_name=history.provider_name,
        provider_symbol=history.provider_symbol,
        adjustment_method=history.adjustment_method,
        currency=history.currency,
        interval=history.interval,
        coverage_note=history.coverage_note,
        fallback_reason=note,
    )
