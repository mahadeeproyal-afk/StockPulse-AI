"""Optional Alpha Vantage daily history provider."""

import json
import logging
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

from app.data.providers.base import (
    Instrument,
    MarketDataError,
    ProviderHealth,
    ProviderRateLimitError,
)


logger = logging.getLogger(__name__)
API_URL = "https://www.alphavantage.co/query"
FREE_DAILY_REQUEST_LIMIT = 25
REQUEST_TIMEOUT_SECONDS = 15
USAGE_DATABASE = Path(__file__).resolve().parents[3] / "data" / "provider_usage.sqlite"
PRICE_COLUMNS = {
    "1. open": "Open",
    "2. high": "High",
    "3. low": "Low",
    "4. close": "Close",
    "5. volume": "Volume",
}


def get_api_key() -> str | None:
    """Read an optional Alpha Vantage key without storing or logging it."""
    key = os.getenv("ALPHA_VANTAGE_API_KEY")
    if key:
        return key.strip() or None

    try:
        secret = st.secrets.get("alpha_vantage_api_key")
    except FileNotFoundError:
        return None
    return str(secret).strip() if secret else None


def _reserve_daily_request(api_key: str) -> None:
    """Conservatively limit this app to Alpha Vantage's documented free quota."""
    key_hash = sha256(api_key.encode("utf-8")).hexdigest()
    request_day = datetime.now(
        timezone(timedelta(hours=5, minutes=30))
    ).date().isoformat()
    USAGE_DATABASE.parent.mkdir(parents=True, exist_ok=True)

    with sqlite3.connect(USAGE_DATABASE, timeout=10) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS provider_daily_usage (
                provider TEXT NOT NULL,
                key_hash TEXT NOT NULL,
                request_day TEXT NOT NULL,
                request_count INTEGER NOT NULL,
                PRIMARY KEY (provider, key_hash, request_day)
            )
            """
        )
        connection.execute("BEGIN IMMEDIATE")
        row = connection.execute(
            """
            SELECT request_count FROM provider_daily_usage
            WHERE provider = ? AND key_hash = ? AND request_day = ?
            """,
            ("alpha_vantage", key_hash, request_day),
        ).fetchone()
        request_count = row[0] if row else 0
        if request_count >= FREE_DAILY_REQUEST_LIMIT:
            raise ProviderRateLimitError(
                "Alpha Vantage's 25-request daily free allowance has been reached."
            )

        connection.execute(
            """
            INSERT INTO provider_daily_usage
                (provider, key_hash, request_day, request_count)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(provider, key_hash, request_day)
            DO UPDATE SET request_count = excluded.request_count
            """,
            ("alpha_vantage", key_hash, request_day, request_count + 1),
        )


class AlphaVantageProvider:
    name = "Alpha Vantage"
    adjustment_method = "Unadjusted (as-traded OHLCV)"

    def __init__(self, api_key: str) -> None:
        self._api_key = api_key

    def fetch_history(
        self, symbol: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        try:
            _reserve_daily_request(self._api_key)
        except ProviderRateLimitError:
            raise
        except (OSError, sqlite3.Error) as exc:
            logger.exception("Could not reserve Alpha Vantage request quota")
            raise MarketDataError(
                "Could not verify the local Alpha Vantage request allowance. "
                "Check local data-storage permissions and try again."
            ) from exc
        query = urllib.parse.urlencode(
            {
                "function": "TIME_SERIES_DAILY",
                "symbol": symbol,
                "outputsize": "compact",
                "apikey": self._api_key,
            }
        )
        request = urllib.request.Request(
            f"{API_URL}?{query}",
            headers={"User-Agent": "StockPulseAI/0.1"},
        )
        try:
            with urllib.request.urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
                payload: Any = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                raise ProviderRateLimitError(
                    "Alpha Vantage rate limit reached. Try again later."
                ) from exc
            if exc.code in (401, 403):
                raise MarketDataError(
                    "Alpha Vantage rejected the request. Verify the API key and "
                    "provider access."
                ) from exc
            logger.warning("Alpha Vantage returned HTTP status %s", exc.code)
            raise MarketDataError(
                "Alpha Vantage could not return historical data."
            ) from exc
        except (
            urllib.error.URLError,
            TimeoutError,
            UnicodeDecodeError,
            json.JSONDecodeError,
        ) as exc:
            logger.warning("Alpha Vantage daily history request failed")
            raise MarketDataError(
                "Alpha Vantage could not return historical data. Check your connection "
                "and try again."
            ) from exc

        if not isinstance(payload, dict):
            raise MarketDataError("Alpha Vantage returned an invalid response format.")

        message = payload.get("Note") or payload.get("Information")
        if message:
            lower_message = str(message).lower()
            if "call frequency" in lower_message or "rate limit" in lower_message:
                raise ProviderRateLimitError(
                    "Alpha Vantage rate limit reached. Try again later."
                )
            if ("apikey" in lower_message or "api key" in lower_message) and (
                "invalid" in lower_message or "missing" in lower_message
            ):
                raise MarketDataError(
                    "Alpha Vantage rejected the API key. Verify the configured key."
                )
            raise MarketDataError("Alpha Vantage could not fulfill this request.")
        error_message = str(payload.get("Error Message") or "")
        if error_message:
            lower_error = error_message.lower()
            if ("apikey" in lower_error or "api key" in lower_error) and (
                "invalid" in lower_error or "missing" in lower_error
            ):
                raise MarketDataError(
                    "Alpha Vantage rejected the API key. Verify the configured key."
                )
            raise MarketDataError(
                "Alpha Vantage did not recognize this BSE ticker or date range."
            )

        time_series = payload.get("Time Series (Daily)")
        if not isinstance(time_series, dict) or not time_series:
            raise MarketDataError("Alpha Vantage returned no daily history for this ticker.")

        try:
            data = pd.DataFrame.from_dict(time_series, orient="index")
        except (TypeError, ValueError) as exc:
            raise MarketDataError(
                "Alpha Vantage returned malformed daily history."
            ) from exc
        data.index = pd.to_datetime(data.index, errors="coerce")
        data = data.rename(columns=PRICE_COLUMNS)
        missing_columns = [column for column in PRICE_COLUMNS.values() if column not in data]
        if missing_columns:
            raise MarketDataError("Alpha Vantage returned an incomplete OHLCV response.")

        data = data.loc[:, list(PRICE_COLUMNS.values())]
        for column in data.columns:
            data[column] = pd.to_numeric(data[column], errors="coerce")
        data = data.dropna(subset=["Close"])
        data = data.loc[
            (data.index.date >= start_date) & (data.index.date <= end_date)
        ].sort_index()
        return data

    def get_latest_quote(self, symbol: str) -> None:
        return None

    def search_instruments(self, query: str) -> tuple[Instrument, ...]:
        return ()

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            name=self.name,
            configured=True,
            detail=(
                "Daily BSE data is available with a key; free responses are compact "
                "and may contain only the latest 100 sessions."
            ),
        )
