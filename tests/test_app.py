from datetime import date, datetime
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from app.data import market_data
from app.data import index_data
from app.data.symbol_universe import load_instrument_directory
from app.data.providers.base import HistoricalData
from app.data.providers import yahoo_provider
from app.main import ACTIVE_PAGE_KEY, NAVIGATION
from app.ui import stock_analysis
from app.ui import dashboard
from app.ui.common import (
    INDIAN_STANDARD_TIME,
    calculate_daily_metrics,
    index_date_in_ist,
    is_incomplete_current_session_bar,
)


APP_PATH = Path(__file__).resolve().parents[1] / "app" / "main.py"


@pytest.fixture(autouse=True)
def clear_market_data_cache(monkeypatch):
    market_data.fetch_historical_data.clear()
    index_data.fetch_index_history.clear()
    monkeypatch.setattr(
        dashboard,
        "fetch_index_history",
        lambda symbol, start_date, end_date: HistoricalData(
            frame=pd.DataFrame(
                columns=["Open", "High", "Low", "Close", "Volume"]
            ),
            retrieved_at=datetime.now(INDIAN_STANDARD_TIME),
            provider_name="Yahoo Finance",
            provider_symbol=symbol,
            adjustment_method="Adjusted OHLC (yfinance auto_adjust=True)",
            fallback_reason="No index data returned.",
        ),
    )
    yield
    market_data.fetch_historical_data.clear()
    index_data.fetch_index_history.clear()


def _history_frame() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "Open": [98.0, 105.0, 108.0],
            "High": [102.0, 112.0, 110.0],
            "Low": [97.0, 104.0, 103.0],
            "Close": [100.0, 110.0, 105.0],
            "Volume": [1000, 2000, 3000],
        },
        index=pd.to_datetime(
            ["2025-01-02", "2025-01-03", "2025-01-06"]
        ),
    )


def _show_stock_analysis(app: AppTest) -> AppTest:
    app.session_state[ACTIVE_PAGE_KEY] = "Stock Analysis"
    return app.run()


def test_dashboard_loads_without_market_data(monkeypatch) -> None:
    from app.data.providers.base import HistoricalData

    def unavailable_index_history(symbol, start_date, end_date):
        return HistoricalData(
            frame=pd.DataFrame(
                columns=["Open", "High", "Low", "Close", "Volume"]
            ),
            retrieved_at=datetime.now(INDIAN_STANDARD_TIME),
            provider_name="Yahoo Finance",
            provider_symbol=symbol,
            adjustment_method="Adjusted OHLC (yfinance auto_adjust=True)",
            fallback_reason="No index data returned.",
        )

    monkeypatch.setattr(
        dashboard,
        "fetch_index_history",
        unavailable_index_history,
    )
    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert any("Market overview" in item.value for item in app.markdown)
    assert len([metric for metric in app.metric if metric.value == "Unavailable"]) == 3


def test_predictions_navigation_shows_disclaimer() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.session_state[ACTIVE_PAGE_KEY] = "Predictions"
    app.run()

    assert not app.exception
    assert any("## Predictions" in item.value for item in app.markdown)
    assert any("Risk disclaimer" in item.value for item in app.warning)


@pytest.mark.parametrize("page", ["Model Arena", "Portfolio", "Watchlist", "Settings"])
def test_placeholder_pages_render(page: str) -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    app.session_state[ACTIVE_PAGE_KEY] = page
    app.run()

    assert not app.exception
    assert any(f"## {page}" in item.value for item in app.markdown)


def test_sidebar_navigation_button_changes_active_page() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    portfolio_button = next(button for button in app.button if button.label == "Portfolio")
    app = portfolio_button.click().run()

    assert not app.exception
    assert app.session_state[ACTIVE_PAGE_KEY] == "Portfolio"
    assert any("## Portfolio" in item.value for item in app.markdown)
    assert (
        next(button for button in app.button if button.label == "Portfolio").proto.type
        == "primary"
    )


def test_dashboard_watchlist_button_navigates_to_watchlist() -> None:
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    watchlist_button = next(
        button for button in app.button if button.label == "Open Watchlist"
    )
    app = watchlist_button.click().run()

    assert not app.exception
    assert app.session_state[ACTIVE_PAGE_KEY] == "Watchlist"
    assert any("## Watchlist" in item.value for item in app.markdown)
    assert (
        next(button for button in app.button if button.label == "Watchlist").proto.type
        == "primary"
    )


@pytest.mark.parametrize(
    "sequence",
    [
        tuple(label for label, _ in NAVIGATION),
        tuple(reversed(tuple(label for label, _ in NAVIGATION))),
        (
            "Portfolio",
            "Dashboard",
            "Settings",
            "Stock Analysis",
            "Watchlist",
            "Predictions",
            "Model Arena",
            "Dashboard",
        ),
    ],
    ids=("forward", "reverse", "varied"),
)
def test_sidebar_navigation_sequences_keep_route_and_highlight_in_sync(
    monkeypatch, sequence: tuple[str, ...]
) -> None:
    class EmptyTicker:
        def __init__(self, symbol: str) -> None:
            pass

        def history(self, **kwargs) -> pd.DataFrame:
            return pd.DataFrame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", EmptyTicker)
    app = AppTest.from_file(str(APP_PATH), default_timeout=10).run()
    page_names = tuple(label for label, _ in NAVIGATION)

    def assert_selected_page(current_app: AppTest, page: str) -> None:
        navigation_buttons = [
            button for button in current_app.button if button.label in page_names
        ]
        assert len(navigation_buttons) == len(page_names)
        assert len({button.proto.id for button in navigation_buttons}) == len(page_names)
        assert current_app.session_state[ACTIVE_PAGE_KEY] == page
        assert [
            button.label
            for button in navigation_buttons
            if button.proto.type == "primary"
        ] == [page]
        if page == "Dashboard":
            assert any("Market overview" in item.value for item in current_app.markdown)
        elif page == "Stock Analysis":
            assert any(item.value == "# Stock Analysis" for item in current_app.markdown)
        else:
            assert any(f"## {page}" in item.value for item in current_app.markdown)

    assert_selected_page(app, "Dashboard")
    for page in sequence:
        button = next(item for item in app.button if item.label == page)
        app = button.click().run()
        assert not app.exception
        assert_selected_page(app, page)
        app.run()
        assert_selected_page(app, page)


def test_stock_analysis_page_loads_with_default_ticker(monkeypatch) -> None:
    class EmptyTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            assert kwargs["interval"] == "1d"
            return pd.DataFrame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", EmptyTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())

    assert not app.exception
    assert any("RELIANCE.NS" in item.value for item in app.caption)
    assert any("No daily history was returned" in item.value for item in app.info)


def test_exchange_selector_changes_default_company_symbol(monkeypatch) -> None:
    class EmptyTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.BO"

        def history(self, **kwargs) -> pd.DataFrame:
            return pd.DataFrame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", EmptyTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())
    app = app.selectbox[0].set_value("BSE").run()

    assert not app.exception
    assert app.selectbox[1].value.yahoo_symbol == "RELIANCE.BO"


def test_provider_choice_resets_when_company_lacks_provider_mapping(monkeypatch) -> None:
    monkeypatch.setattr(stock_analysis, "get_api_key", lambda: "test-key")
    monkeypatch.setattr(
        stock_analysis,
        "fetch_historical_data",
        lambda symbol, start_date, end_date, **kwargs: HistoricalData(
            frame=pd.DataFrame(columns=["Open", "High", "Low", "Close", "Volume"]),
            retrieved_at=datetime.now(INDIAN_STANDARD_TIME),
            provider_name=kwargs["provider_name"],
            provider_symbol=symbol,
            adjustment_method="Test data",
        ),
    )
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())
    app = app.selectbox[0].set_value("BSE").run()
    app = app.selectbox[2].set_value("Alpha Vantage").run()
    infosys = next(option for option in app.selectbox[1].options if "Infosys" in option)
    app = app.selectbox[1].select(infosys).run()

    assert not app.exception
    assert app.selectbox[2].value in ("Automatic", "Yahoo Finance")


def test_custom_history_range_shows_date_selector(monkeypatch) -> None:
    class EmptyTicker:
        def __init__(self, symbol: str) -> None:
            pass

        def history(self, **kwargs) -> pd.DataFrame:
            return pd.DataFrame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", EmptyTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())
    app = app.selectbox[3].set_value("Custom").run()

    assert not app.exception
    assert len(app.date_input) == 1


def test_searchable_company_selector_updates_ticker(monkeypatch) -> None:
    requested_symbols = []

    class EmptyTicker:
        def __init__(self, symbol: str) -> None:
            requested_symbols.append(symbol)

        def history(self, **kwargs) -> pd.DataFrame:
            return pd.DataFrame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", EmptyTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())
    company_selector = app.selectbox[1]
    infosys_option = next(option for option in company_selector.options if "Infosys" in option)
    app = company_selector.select(infosys_option).run()

    assert not app.exception
    assert requested_symbols[-1] == "INFY.NS"
    assert any("INFY.NS" in item.value for item in app.caption)


@pytest.mark.parametrize("ticker", ["INVALID!"])
def test_invalid_ticker_is_rejected_without_provider_request(monkeypatch, ticker) -> None:
    request_count = 0

    class EmptyTicker:
        def __init__(self, symbol: str) -> None:
            nonlocal request_count
            assert symbol == "RELIANCE.NS"
            request_count += 1

        def history(self, **kwargs) -> pd.DataFrame:
            assert kwargs["interval"] == "1d"
            return pd.DataFrame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", EmptyTicker)
    app = AppTest.from_file(str(APP_PATH)).run()
    app = _show_stock_analysis(app)
    requests_before_invalid_input = request_count
    app = app.text_input[0].set_value(ticker).run()

    assert not app.exception
    assert any("unsupported characters" in item.value for item in app.error)
    assert request_count == requests_before_invalid_input


def test_blank_ticker_is_rejected() -> None:
    with pytest.raises(market_data.InvalidTickerError, match="Enter a ticker symbol"):
        market_data.normalize_ticker("")


@pytest.mark.parametrize("ticker", ["AAPL", "RELIANCE"])
def test_non_indian_exchange_ticker_is_rejected(ticker: str) -> None:
    with pytest.raises(market_data.InvalidTickerError, match="ending in"):
        market_data.normalize_ticker(ticker)


def test_supported_exchange_suffixes_are_normalized() -> None:
    assert market_data.normalize_ticker(" reliance.ns ") == "RELIANCE.NS"
    assert market_data.normalize_ticker("reliance.bo") == "RELIANCE.BO"
    assert market_data.normalize_ticker("reliance.bse") == "RELIANCE.BSE"
    assert market_data.normalize_ticker(" ^nsei ") == "^NSEI"
    assert market_data.normalize_ticker("^BSESN") == "^BSESN"
    assert market_data.normalize_ticker("^INDIAVIX") == "^INDIAVIX"


def test_empty_history_is_reported_without_chart(monkeypatch) -> None:
    class EmptyTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            assert kwargs["interval"] == "1d"
            return pd.DataFrame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", EmptyTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())

    assert not app.exception
    assert any("No daily history was returned" in item.value for item in app.info)
    assert len(app.get("plotly_chart")) == 0


def test_incomplete_ohlcv_response_is_reported(monkeypatch) -> None:
    class IncompleteTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            assert kwargs["interval"] == "1d"
            return pd.DataFrame(
                {"Close": [100.0], "Volume": [1000]},
                index=pd.to_datetime(["2025-01-02"]),
            )

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", IncompleteTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())

    assert not app.exception
    assert any("missing required columns" in item.value for item in app.error)
    assert len(app.get("plotly_chart")) == 0


def test_one_trading_day_shows_insufficient_change_metrics(monkeypatch) -> None:
    class SingleDayTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            assert kwargs["interval"] == "1d"
            data = _history_frame().iloc[-1:].copy()
            data["Volume"] = pd.NA
            return data

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", SingleDayTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())
    metrics = {metric.label: metric.value for metric in app.metric}

    assert not app.exception
    assert metrics["Latest available price"] == "₹105.00"
    assert metrics["Previous completed close"] == "Unavailable"
    assert metrics["Volume"] == "Unavailable"
    rendered = "\n".join(item.value for item in app.markdown)
    assert "Session change" in rendered
    assert rendered.count("Insufficient data") == 2
    assert any("At least two daily bars" in item.value for item in app.info)


def test_yahoo_rate_limit_is_reported(monkeypatch) -> None:
    class RateLimitedTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            assert kwargs["interval"] == "1d"
            raise yahoo_provider.yf.exceptions.YFRateLimitError()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", RateLimitedTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())

    assert not app.exception
    assert any("rate limit reached" in item.value for item in app.error)


def test_network_failure_is_logged_and_reported(monkeypatch, caplog) -> None:
    class UnavailableTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            assert kwargs["interval"] == "1d"
            raise ConnectionError("network unavailable")

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", UnavailableTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())

    assert not app.exception
    assert any("Could not retrieve historical data" in item.value for item in app.error)
    assert "Yahoo Finance history request failed" in caplog.text


def test_valid_history_displays_metrics_and_chart(monkeypatch) -> None:
    class HistoryTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            assert kwargs["interval"] == "1d"
            return _history_frame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", HistoryTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())
    metrics = {metric.label: metric.value for metric in app.metric}

    assert not app.exception
    assert metrics["Latest available price"] == "₹105.00"
    assert metrics["Previous completed close"] == "₹110.00"
    assert metrics["Volume"] == "3,000"
    assert len(app.get("plotly_chart")) == 2
    rendered = "\n".join(item.value for item in app.markdown)
    assert "-₹5.00" in rendered
    assert "-4.55%" in rendered
    assert "color: #F87171" in rendered
    assert "delta" not in rendered


def test_positive_session_change_is_green(monkeypatch) -> None:
    data = _history_frame()
    data.loc[data.index[-1], "Close"] = 115.0
    data.loc[data.index[-1], "High"] = 117.0

    class PositiveHistoryTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            return data

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", PositiveHistoryTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())
    rendered = "\n".join(item.value for item in app.markdown)

    assert not app.exception
    assert "₹5.00" in rendered
    assert "+4.55%" in rendered
    assert "color: #36D6A0" in rendered


def test_metric_row_keeps_all_five_metrics_without_duplicate_changes(monkeypatch) -> None:
    class HistoryTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            return _history_frame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", HistoryTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())
    metrics = {metric.label: metric.value for metric in app.metric}
    rendered = "\n".join(item.value for item in app.markdown)

    assert not app.exception
    assert metrics["Latest available price"] == "₹105.00"
    assert metrics["Previous completed close"] == "₹110.00"
    assert metrics["Volume"] == "3,000"
    assert "Session change" in rendered
    assert "Session change (%)" in rendered
    assert rendered.count("-₹5.00") == 1
    assert rendered.count("-4.55%") == 1
    assert 'class="sp-badge">HISTORICAL DAILY DATA</span>' in rendered


def test_price_chart_selection_and_optional_sma_overlays() -> None:
    data = _history_frame()

    line_chart = stock_analysis._build_price_chart(data, "Line", False, False)
    candle_chart = stock_analysis._build_price_chart(data, "Candlestick", True, True)

    assert line_chart.data[0].type == "scatter"
    assert candle_chart.data[0].type == "candlestick"
    assert [trace.name for trace in candle_chart.data] == [
        "Daily OHLC",
        "SMA 20",
        "SMA 50",
    ]


def test_price_chart_control_exposes_line_and_candlestick(monkeypatch) -> None:
    class HistoryTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            return _history_frame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", HistoryTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())

    assert app.radio[0].options == ["Line", "Candlestick"]
    app = app.radio[0].set_value("Candlestick").run()
    assert not app.exception
    assert app.radio[0].value == "Candlestick"


def test_directory_reload_button_reruns_without_provider_call(monkeypatch) -> None:
    class EmptyTicker:
        def __init__(self, symbol: str) -> None:
            pass

        def history(self, **kwargs) -> pd.DataFrame:
            return pd.DataFrame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", EmptyTicker)
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())
    reload_button = next(
        button for button in app.button if button.label == "Reload curated list"
    )
    app = reload_button.click().run()

    assert not app.exception
    assert any("Stock Analysis" in item.value for item in app.markdown)


def test_fetch_uses_adjusted_daily_data_and_inclusive_end_date(monkeypatch) -> None:
    recorded = {}

    class HistoryTicker:
        def __init__(self, symbol: str) -> None:
            recorded["symbol"] = symbol

        def history(self, **kwargs) -> pd.DataFrame:
            recorded.update(kwargs)
            return _history_frame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", HistoryTicker)
    market_data.fetch_historical_data.clear()

    result = market_data.fetch_historical_data(
        "reliance.ns",
        pd.Timestamp("2025-01-01").date(),
        pd.Timestamp("2025-01-06").date(),
    )

    assert recorded["symbol"] == "RELIANCE.NS"
    assert recorded["start"] == pd.Timestamp("2025-01-01")
    assert recorded["end"] == pd.Timestamp("2025-01-07")
    assert recorded["interval"] == "1d"
    assert recorded["auto_adjust"] is True
    assert recorded["actions"] is False
    assert result.frame.index.is_monotonic_increasing
    assert result.retrieved_at.strftime("%Z") == "IST"


def test_history_is_sorted_deduplicated_and_missing_closes_are_removed(monkeypatch) -> None:
    data = pd.DataFrame(
        {
            "Open": [108.0, 98.0, 120.0, 110.0],
            "High": [112.0, 102.0, 125.0, 115.0],
            "Low": [104.0, 97.0, 118.0, 108.0],
            "Close": [110.0, 100.0, 123.0, None],
            "Volume": [2000, 1000, 3000, 4000],
        },
        index=pd.to_datetime(
            ["2025-01-03", "2025-01-02", "2025-01-03", "2025-01-04"]
        ),
    )

    class DuplicateTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            assert kwargs["interval"] == "1d"
            return data

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", DuplicateTicker)
    result = market_data.fetch_historical_data(
        "RELIANCE.NS",
        pd.Timestamp("2025-01-01").date(),
        pd.Timestamp("2025-01-06").date(),
    )

    assert list(result.frame["Close"]) == [100.0, 123.0]
    assert list(result.frame.index.date) == [
        pd.Timestamp("2025-01-02").date(),
        pd.Timestamp("2025-01-03").date(),
    ]


def test_incomplete_current_session_label_logic() -> None:
    today = date(2026, 12, 10)

    before_open = datetime(2026, 12, 10, 9, 14, tzinfo=INDIAN_STANDARD_TIME)
    at_open = datetime(2026, 12, 10, 9, 15, tzinfo=INDIAN_STANDARD_TIME)
    before_close = datetime(2026, 12, 10, 15, 29, tzinfo=INDIAN_STANDARD_TIME)
    after_close = datetime(2026, 12, 10, 15, 30, tzinfo=INDIAN_STANDARD_TIME)
    weekend = datetime(2026, 12, 12, 12, 0, tzinfo=INDIAN_STANDARD_TIME)

    assert not is_incomplete_current_session_bar(today, before_open)
    assert is_incomplete_current_session_bar(today, at_open)
    assert is_incomplete_current_session_bar(today, before_close)
    assert not is_incomplete_current_session_bar(today, after_close)
    assert not is_incomplete_current_session_bar(date(2026, 12, 9), before_close)
    assert not is_incomplete_current_session_bar(date(2026, 12, 12), weekend)


@pytest.mark.parametrize(
    ("latest_close", "expected_change", "expected_percent"),
    [(110.0, 10.0, 10.0), (95.0, -5.0, -5.0), (100.0, 0.0, 0.0)],
)
def test_daily_metrics_handle_positive_negative_and_zero_changes(
    latest_close: float, expected_change: float, expected_percent: float
) -> None:
    data = pd.DataFrame(
        {"Close": [100.0, latest_close], "Volume": [1000, 2000]},
        index=pd.to_datetime(["2025-01-02", "2025-01-03"]),
    )

    metrics = calculate_daily_metrics(data)

    assert metrics.previous_close == 100.0
    assert metrics.change == expected_change
    assert metrics.change_percent == expected_percent


def test_index_date_is_converted_to_ist_before_display() -> None:
    timestamp = pd.Timestamp("2025-01-02 20:00:00", tz="UTC")

    assert index_date_in_ist(timestamp) == date(2025, 1, 3)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        (5.0, "#36D6A0"),
        (-5.0, "#F87171"),
        (0.0, "#8B9BB1"),
        (None, "#8B9BB1"),
    ],
)
def test_price_change_color_is_directional_and_zero_is_neutral(
    change: float | None, expected: str
) -> None:
    assert stock_analysis._change_color(change) == expected


def test_incomplete_session_badge_is_amber_and_warning_remains_visible(
    monkeypatch,
) -> None:
    class HistoryTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            return _history_frame()

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", HistoryTicker)
    monkeypatch.setattr(
        stock_analysis, "is_incomplete_current_session_bar", lambda bar_date: True
    )
    app = _show_stock_analysis(AppTest.from_file(str(APP_PATH)).run())

    rendered = "\n".join(item.value for item in app.markdown)
    assert not app.exception
    assert 'class="sp-badge sp-badge--warning">INCOMPLETE SESSION BAR' in rendered
    assert any("Today's daily bar is incomplete" in item.value for item in app.warning)
    assert any("#FBBF24" in item.value for item in app.markdown)


def test_invalid_ohlc_rows_are_removed_without_filling_prices(monkeypatch) -> None:
    data = pd.DataFrame(
        {
            "Open": [100.0, 100.0, 100.0, 100.0],
            "High": [105.0, 99.0, 105.0, 105.0],
            "Low": [98.0, 95.0, None, 98.0],
            "Close": [103.0, 98.0, 103.0, -1.0],
            "Volume": [1000, 1000, 1000, 1000],
        },
        index=pd.date_range("2025-01-02", periods=4, freq="D"),
    )

    class MalformedTicker:
        def __init__(self, symbol: str) -> None:
            assert symbol == "RELIANCE.NS"

        def history(self, **kwargs) -> pd.DataFrame:
            return data

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", MalformedTicker)
    result = market_data.fetch_historical_data(
        "RELIANCE.NS",
        date(2025, 1, 1),
        date(2025, 1, 5),
        provider_name="Yahoo Finance",
    )

    assert list(result.frame["Close"]) == [103.0]
    assert list(result.frame.index.date) == [date(2025, 1, 2)]


def test_negative_volume_is_reported_as_unavailable_not_replaced(monkeypatch) -> None:
    data = pd.DataFrame(
        {
            "Open": [100.0],
            "High": [102.0],
            "Low": [99.0],
            "Close": [101.0],
            "Volume": [-1],
        },
        index=pd.to_datetime(["2025-01-02"]),
    )

    class NegativeVolumeTicker:
        def __init__(self, symbol: str) -> None:
            pass

        def history(self, **kwargs) -> pd.DataFrame:
            return data

    monkeypatch.setattr(yahoo_provider.yf, "Ticker", NegativeVolumeTicker)
    result = market_data.fetch_historical_data(
        "RELIANCE.NS",
        date(2025, 1, 1),
        date(2025, 1, 3),
        provider_name="Yahoo Finance",
    )

    assert len(result.frame) == 1
    assert pd.isna(result.frame["Volume"].iloc[0])


def test_curated_directory_has_unique_provider_symbols() -> None:
    load_instrument_directory.clear()
    instruments = load_instrument_directory()

    symbols = [(instrument.exchange, instrument.yahoo_symbol) for instrument in instruments]
    assert len(symbols) == len(set(symbols))
    assert {instrument.exchange for instrument in instruments} == {"NSE", "BSE"}
    assert all(instrument.instrument_type == "Equity" for instrument in instruments)
