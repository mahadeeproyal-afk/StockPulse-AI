import json
import sqlite3
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256

import pandas as pd
import pytest

from app.data import index_data, market_data
from app.data.providers import alpha_vantage_provider
from app.data.providers.base import Instrument, MarketDataError, ProviderRateLimitError
from app.data.index_data import fetch_index_history, normalize_index_symbol
from app.data.symbol_universe import load_instrument_directory, load_index_directory
from app.ui.stock_analysis import _instrument_label, _provider_options


@pytest.fixture(autouse=True)
def clear_index_history_cache():
    fetch_index_history.clear()
    yield
    fetch_index_history.clear()


def _daily_frame(day: date) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Open": [100.0],
            "High": [102.0],
            "Low": [99.0],
            "Close": [101.0],
            "Volume": [1000],
        },
        index=pd.DatetimeIndex([pd.Timestamp(day)]),
    )


def test_automatic_mode_falls_back_and_labels_actual_provider(monkeypatch) -> None:
    today = datetime.now(market_data.INDIAN_STANDARD_TIME).date()

    class EmptyYahoo:
        name = "Yahoo Finance"
        adjustment_method = "Adjusted OHLC (dividend/split adjusted)"

        def fetch_history(self, symbol, start_date, end_date):
            return pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"])

    class AvailableAlphaVantage:
        name = "Alpha Vantage"
        adjustment_method = "Unadjusted (as-traded OHLCV)"

        def __init__(self, api_key):
            assert api_key == "test-key"

        def fetch_history(self, symbol, start_date, end_date):
            assert symbol == "RELIANCE.BSE"
            return _daily_frame(today)

    monkeypatch.setattr(market_data, "YahooFinanceProvider", EmptyYahoo)
    monkeypatch.setattr(
        market_data, "AlphaVantageProvider", AvailableAlphaVantage
    )
    market_data.fetch_historical_data.clear()

    result = market_data.fetch_historical_data(
        "RELIANCE.BO",
        today - timedelta(days=30),
        today,
        provider_name="Automatic",
        alpha_vantage_symbol="RELIANCE.BSE",
        alpha_api_key="test-key",
    )

    assert result.provider_name == "Alpha Vantage"
    assert result.provider_symbol == "RELIANCE.BSE"
    assert result.adjustment_method == "Unadjusted (as-traded OHLCV)"
    assert result.fallback_reason
    assert "Yahoo Finance returned no data" in result.fallback_reason


def test_curated_company_selector_has_distinct_search_labels() -> None:
    instruments = load_instrument_directory()
    labels = {_instrument_label(instrument) for instrument in instruments}

    assert "Reliance Industries · NSE · RELIANCE.NS" in labels
    assert "Reliance Industries · BSE · RELIANCE.BO" in labels
    assert len(labels) == len(instruments)


def test_alpha_provider_is_only_offered_for_a_configured_supported_symbol() -> None:
    directory = load_instrument_directory()
    bse_reliance = next(
        item
        for item in directory
        if item.exchange == "BSE" and item.company_name == "Reliance Industries"
    )
    bse_infosys = next(
        item
        for item in directory
        if item.exchange == "BSE" and item.company_name == "Infosys"
    )

    assert _provider_options(bse_reliance, None, bse_reliance.yahoo_symbol) == (
        "Automatic",
        "Yahoo Finance",
    )
    assert _provider_options(
        bse_reliance, "configured-key", bse_reliance.yahoo_symbol
    ) == ("Automatic", "Yahoo Finance", "Alpha Vantage")
    assert _provider_options(
        bse_infosys, "configured-key", bse_infosys.yahoo_symbol
    ) == ("Automatic", "Yahoo Finance")
    unlisted_bse = Instrument(
        company_name="",
        exchange="BSE",
        instrument_type="Equity",
        yahoo_symbol="UNKNOWN.BSE",
    )
    assert _provider_options(unlisted_bse, "configured-key", "UNKNOWN.BSE") == (
        "Automatic",
    )


def test_alpha_vantage_parses_daily_data_without_claiming_adjustment(
    monkeypatch,
) -> None:
    monkeypatch.setattr(alpha_vantage_provider, "_reserve_daily_request", lambda key: None)
    payload = {
        "Time Series (Daily)": {
            "2025-01-03": {
                "1. open": "101.00",
                "2. high": "103.00",
                "3. low": "100.00",
                "4. close": "102.00",
                "5. volume": "1234",
            },
            "2025-01-02": {
                "1. open": "99.00",
                "2. high": "102.00",
                "3. low": "98.00",
                "4. close": "101.00",
                "5. volume": "2345",
            },
        }
    }

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(
        alpha_vantage_provider.urllib.request,
        "urlopen",
        lambda request, timeout: Response(),
    )
    provider = alpha_vantage_provider.AlphaVantageProvider("test-key")

    result = provider.fetch_history(
        "RELIANCE.BSE", date(2025, 1, 2), date(2025, 1, 3)
    )

    assert list(result["Close"]) == [101.0, 102.0]
    assert result.index.is_monotonic_increasing
    assert provider.adjustment_method == "Unadjusted (as-traded OHLCV)"
    assert provider.get_latest_quote("RELIANCE.BSE") is None


def test_alpha_vantage_rate_limit_is_reported_without_network(
    monkeypatch,
) -> None:
    monkeypatch.setattr(alpha_vantage_provider, "_reserve_daily_request", lambda key: None)
    payload = {"Note": "Thank you for using Alpha Vantage! Our standard API call frequency is 5 calls per minute."}

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(
        alpha_vantage_provider.urllib.request,
        "urlopen",
        lambda request, timeout: Response(),
    )

    with pytest.raises(ProviderRateLimitError, match="rate limit reached"):
        alpha_vantage_provider.AlphaVantageProvider("test-key").fetch_history(
            "RELIANCE.BSE", date(2025, 1, 1), date(2025, 1, 2)
        )


def test_alpha_vantage_daily_allowance_is_enforced_and_key_is_hashed(
    monkeypatch, tmp_path
) -> None:
    database = tmp_path / "provider_usage.sqlite"
    monkeypatch.setattr(alpha_vantage_provider, "USAGE_DATABASE", database)
    api_key = "private-test-key"

    for _ in range(alpha_vantage_provider.FREE_DAILY_REQUEST_LIMIT):
        alpha_vantage_provider._reserve_daily_request(api_key)

    with sqlite3.connect(database) as connection:
        row = connection.execute(
            "SELECT key_hash, request_count FROM provider_daily_usage"
        ).fetchone()

    assert row == (sha256(api_key.encode("utf-8")).hexdigest(), 25)
    with pytest.raises(ProviderRateLimitError, match="25-request"):
        alpha_vantage_provider._reserve_daily_request(api_key)


@pytest.mark.parametrize(
    ("payload", "message"),
    [
        ([], "invalid response format"),
        (
            {"Time Series (Daily)": {"2025-01-02": 101}},
            "incomplete OHLCV response",
        ),
        (
            {"Information": "The apikey is invalid or missing."},
            "rejected the API key",
        ),
        (
            {"Error Message": "The API key is invalid."},
            "rejected the API key",
        ),
    ],
)
def test_alpha_vantage_reports_malformed_responses_and_invalid_keys(
    monkeypatch, payload, message
) -> None:
    monkeypatch.setattr(alpha_vantage_provider, "_reserve_daily_request", lambda key: None)

    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def read(self):
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(
        alpha_vantage_provider.urllib.request,
        "urlopen",
        lambda request, timeout: Response(),
    )

    with pytest.raises(MarketDataError, match=message):
        alpha_vantage_provider.AlphaVantageProvider("test-key").fetch_history(
            "RELIANCE.BSE", date(2025, 1, 1), date(2025, 1, 3)
        )


def test_alpha_vantage_quota_storage_failure_is_reported(monkeypatch) -> None:
    def fail_quota_reservation(api_key):
        raise sqlite3.OperationalError("database unavailable")

    monkeypatch.setattr(
        alpha_vantage_provider, "_reserve_daily_request", fail_quota_reservation
    )

    with pytest.raises(MarketDataError, match="local Alpha Vantage request allowance"):
        alpha_vantage_provider.AlphaVantageProvider("test-key").fetch_history(
            "RELIANCE.BSE", date(2025, 1, 1), date(2025, 1, 3)
        )


def test_index_directory_contains_only_the_three_approved_indices() -> None:
    indices = load_index_directory()

    assert [(item.name, item.exchange, item.yahoo_symbol) for item in indices] == [
        ("NIFTY 50", "NSE", "^NSEI"),
        ("SENSEX", "BSE", "^BSESN"),
        ("INDIA VIX", "NSE", "^INDIAVIX"),
    ]
    assert all(item.instrument_type == "Index" for item in indices)
    assert len({item.yahoo_symbol for item in indices}) == 3


@pytest.mark.parametrize("symbol", ["^NSEI", "^BSESN", "^INDIAVIX"])
def test_index_symbols_are_accepted(symbol: str) -> None:
    assert normalize_index_symbol(symbol.lower()) == symbol


@pytest.mark.parametrize(
    "symbol",
    ["^GSPC", "RELIANCE.NS", "RELIANCE", "", "NOT-AN-INDEX"],
)
def test_unrelated_symbols_are_rejected_from_index_directory(symbol: str) -> None:
    with pytest.raises(ValueError):
        normalize_index_symbol(symbol)


def test_index_history_retrieval_uses_yahoo_and_preserves_metadata(monkeypatch) -> None:
    requested = {}
    today = datetime.now(market_data.INDIAN_STANDARD_TIME).date()

    class YahooIndex:
        name = "Yahoo Finance"
        adjustment_method = "Adjusted OHLC (yfinance auto_adjust=True)"

        def fetch_history(self, symbol, start_date, end_date):
            requested.update(
                symbol=symbol,
                start_date=start_date,
                end_date=end_date,
            )
            return pd.DataFrame(
                {
                    "Open": [24500.0],
                    "High": [24650.0],
                    "Low": [24400.0],
                    "Close": [24600.0],
                    "Volume": [0],
                },
                index=pd.DatetimeIndex([pd.Timestamp(today)]),
            )

    monkeypatch.setattr(index_data, "YahooFinanceProvider", YahooIndex)

    result = fetch_index_history(
        "^NSEI",
        today - timedelta(days=30),
        today,
    )

    assert requested["symbol"] == "^NSEI"
    assert list(result.frame["Close"]) == [24600.0]
    assert result.provider_name == "Yahoo Finance"
    assert result.provider_symbol == "^NSEI"
    assert result.frame.index[-1].date() == today
    assert result.retrieved_at.tzinfo is not None
    assert result.fallback_reason is None


def test_index_history_accepts_missing_volume(monkeypatch) -> None:
    today = datetime.now(market_data.INDIAN_STANDARD_TIME).date()

    class YahooIndex:
        name = "Yahoo Finance"
        adjustment_method = "Adjusted OHLC (yfinance auto_adjust=True)"

        def fetch_history(self, symbol, start_date, end_date):
            return pd.DataFrame(
                {
                    "Open": [15000.0],
                    "High": [15100.0],
                    "Low": [14950.0],
                    "Close": [15050.0],
                },
                index=pd.DatetimeIndex([pd.Timestamp(today)]),
            )

    monkeypatch.setattr(index_data, "YahooFinanceProvider", YahooIndex)
    result = fetch_index_history("^BSESN", today - timedelta(days=30), today)

    assert len(result.frame) == 1
    assert pd.isna(result.frame["Volume"].iloc[0])


def test_empty_index_history_is_reported(monkeypatch) -> None:
    today = datetime.now(market_data.INDIAN_STANDARD_TIME).date()

    class EmptyYahooIndex:
        name = "Yahoo Finance"
        adjustment_method = "Adjusted OHLC (yfinance auto_adjust=True)"

        def fetch_history(self, symbol, start_date, end_date):
            return pd.DataFrame()

    monkeypatch.setattr(index_data, "YahooFinanceProvider", EmptyYahooIndex)
    result = fetch_index_history("^INDIAVIX", today - timedelta(days=30), today)

    assert result.frame.empty
    assert result.provider_name == "Yahoo Finance"
    assert "no index data" in result.fallback_reason


def test_malformed_index_history_is_rejected(monkeypatch) -> None:
    today = datetime.now(market_data.INDIAN_STANDARD_TIME).date()

    class MalformedYahooIndex:
        name = "Yahoo Finance"
        adjustment_method = "Adjusted OHLC (yfinance auto_adjust=True)"

        def fetch_history(self, symbol, start_date, end_date):
            return pd.DataFrame(
                {"Close": [100.0]},
                index=pd.DatetimeIndex([pd.Timestamp(today)]),
            )

    monkeypatch.setattr(index_data, "YahooFinanceProvider", MalformedYahooIndex)

    with pytest.raises(MarketDataError, match="missing required columns"):
        fetch_index_history("^NSEI", today - timedelta(days=30), today)


def test_non_dataframe_index_response_is_rejected(monkeypatch) -> None:
    today = datetime.now(market_data.INDIAN_STANDARD_TIME).date()

    class InvalidYahooIndex:
        name = "Yahoo Finance"
        adjustment_method = "Adjusted OHLC (yfinance auto_adjust=True)"

        def fetch_history(self, symbol, start_date, end_date):
            return {"Close": [100.0]}

    monkeypatch.setattr(index_data, "YahooFinanceProvider", InvalidYahooIndex)

    with pytest.raises(MarketDataError, match="invalid response"):
        fetch_index_history("^NSEI", today - timedelta(days=30), today)


def test_stale_index_history_is_marked_historical(monkeypatch) -> None:
    today = datetime.now(market_data.INDIAN_STANDARD_TIME).date()
    stale_date = today - timedelta(days=30)

    class StaleYahooIndex:
        name = "Yahoo Finance"
        adjustment_method = "Adjusted OHLC (yfinance auto_adjust=True)"

        def fetch_history(self, symbol, start_date, end_date):
            return pd.DataFrame(
                {
                    "Open": [15000.0],
                    "High": [15100.0],
                    "Low": [14950.0],
                    "Close": [15050.0],
                    "Volume": [0],
                },
                index=pd.DatetimeIndex([pd.Timestamp(stale_date)]),
            )

    monkeypatch.setattr(index_data, "YahooFinanceProvider", StaleYahooIndex)
    result = fetch_index_history("^NSEI", stale_date - timedelta(days=30), today)

    assert result.coverage_note
    assert "not current" in result.coverage_note


def test_index_provider_error_is_reported_without_silent_fallback(monkeypatch) -> None:
    today = datetime.now(market_data.INDIAN_STANDARD_TIME).date()

    class BrokenYahooIndex:
        name = "Yahoo Finance"
        adjustment_method = "Adjusted OHLC (yfinance auto_adjust=True)"

        def fetch_history(self, symbol, start_date, end_date):
            raise MarketDataError("Yahoo Finance is unavailable.")

    monkeypatch.setattr(index_data, "YahooFinanceProvider", BrokenYahooIndex)

    with pytest.raises(MarketDataError, match="unavailable"):
        fetch_index_history("^NSEI", today - timedelta(days=30), today)
