"""Historical stock research page and its Plotly charts."""

from datetime import date, datetime, timedelta

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from app.data.market_data import (
    HistoricalData,
    InvalidTickerError,
    MarketDataError,
    fetch_historical_data,
    normalize_ticker,
)
from app.data.providers.alpha_vantage_provider import get_api_key
from app.data.providers.base import Instrument
from app.data.symbol_universe import load_instrument_directory
from app.ui.common import (
    INDIAN_STANDARD_TIME,
    calculate_daily_metrics,
    format_inr,
    index_date_in_ist,
    is_incomplete_current_session_bar,
)


RANGE_DAYS = {
    "1M": 30,
    "3M": 90,
    "6M": 183,
    "1Y": 365,
    "5Y": 1825,
}


def render_stock_analysis() -> None:
    st.markdown('<div class="sp-overline">RESEARCH · HISTORICAL DATA</div>', unsafe_allow_html=True)
    st.markdown("# Stock Analysis")
    st.caption("Daily market history only. No real-time quote is available in this workspace.")

    directory = load_instrument_directory()
    exchange_filter, refresh_column = st.columns((3, 1))
    with exchange_filter:
        exchange = st.selectbox("Exchange", ("All", "NSE", "BSE"), key="exchange_filter")
    with refresh_column:
        if st.button(
            "Reload curated list",
            icon=":material/refresh:",
            use_container_width=True,
        ):
            load_instrument_directory.clear()
            st.rerun()

    instruments = tuple(
        item for item in directory if exchange == "All" or item.exchange == exchange
    )
    if not instruments:
        st.warning(f"No curated instruments are available for {exchange}.")
        return

    default_index = next(
        (index for index, item in enumerate(instruments) if item.yahoo_symbol == "RELIANCE.NS"),
        0,
    )
    selected_instrument = st.selectbox(
        "Search company or ticker",
        instruments,
        index=default_index,
        format_func=_instrument_label,
        key=f"company_selector_{exchange}",
        help="Type part of a company name or ticker to filter the curated directory.",
    )

    with st.expander("Use a different provider ticker", expanded=False):
        manual_symbol = st.text_input(
            "Provider ticker",
            placeholder="For example, RELIANCE.NS or RELIANCE.BO",
            key="manual_provider_ticker",
        ).strip()

    instrument = _instrument_for_symbol(directory, manual_symbol) if manual_symbol else selected_instrument
    symbol = _symbol_for_instrument(instrument, manual_symbol)
    alpha_key = get_api_key()
    provider_options = _provider_options(instrument, alpha_key, symbol)
    control_columns = st.columns((1, 1, 1))
    with control_columns[0]:
        provider_choice = st.selectbox("Data source", provider_options, key="data_source")
    with control_columns[1]:
        range_choice = st.selectbox(
            "History range",
            ("1M", "3M", "6M", "1Y", "5Y", "Custom"),
            index=3,
            key="history_range",
        )
    with control_columns[2]:
        chart_type = st.radio(
            "Price chart",
            ("Line", "Candlestick"),
            horizontal=True,
            key="price_chart_type",
        )

    if range_choice == "Custom":
        today = datetime.now(INDIAN_STANDARD_TIME).date()
        selected_dates = st.date_input(
            "Custom date range",
            value=(today - timedelta(days=365), today),
            max_value=today,
            key="custom_history_dates",
        )
        if not isinstance(selected_dates, (tuple, list)) or len(selected_dates) != 2:
            st.info("Select both dates to load historical data.")
            return
        start_date, end_date = selected_dates
    else:
        end_date = datetime.now(INDIAN_STANDARD_TIME).date()
        start_date = end_date - timedelta(days=RANGE_DAYS[range_choice])
        st.caption(
            f"Showing approximately {range_choice} of daily history "
            f"({start_date.isoformat()} through {end_date.isoformat()})."
        )

    overlay_columns = st.columns((1, 1, 3))
    with overlay_columns[0]:
        show_sma20 = st.checkbox("SMA 20", value=False, key="show_sma20")
    with overlay_columns[1]:
        show_sma50 = st.checkbox("SMA 50", value=False, key="show_sma50")

    if manual_symbol:
        try:
            symbol = normalize_ticker(manual_symbol)
        except InvalidTickerError as exc:
            st.error(str(exc))
            return

    alpha_symbol = instrument.alpha_vantage_symbol
    if provider_choice == "Alpha Vantage" and not alpha_key:
        st.error("Alpha Vantage is not configured. Add a key in environment or Streamlit secrets.")
        return

    try:
        with st.spinner("Loading historical market data..."):
            history = fetch_historical_data(
                symbol,
                start_date,
                end_date,
                provider_name=provider_choice,
                alpha_vantage_symbol=alpha_symbol,
                alpha_api_key=alpha_key or "",
            )
    except (InvalidTickerError, MarketDataError, ValueError) as exc:
        st.error(str(exc))
        _show_disclaimer()
        return

    if history.frame.empty:
        _render_instrument_header(instrument, symbol, None, None, False)
        st.info("No daily history was returned for this ticker and date range.")
        _render_source_details(history, instrument)
        _show_disclaimer()
        return

    last_bar_date = index_date_in_ist(history.frame.index[-1])
    incomplete_bar = is_incomplete_current_session_bar(last_bar_date)
    metrics = calculate_daily_metrics(history.frame)
    _render_instrument_header(
        instrument,
        symbol,
        history,
        metrics.latest_price,
        incomplete_bar,
    )

    metric_columns = st.columns(5)
    metric_columns[0].metric(
        "Latest available price",
        format_inr(metrics.latest_price),
    )
    metric_columns[1].metric(
        "Previous completed close",
        format_inr(metrics.previous_close) if metrics.previous_close is not None else "Unavailable",
    )
    _render_change_metric(
        metric_columns[2],
        "Session change",
        format_inr(metrics.change) if metrics.change is not None else "Insufficient data",
        metrics.change,
    )
    _render_change_metric(
        metric_columns[3],
        "Session change (%)",
        f"{metrics.change_percent:+.2f}%"
        if metrics.change_percent is not None
        else "Insufficient data",
        metrics.change_percent,
    )
    metric_columns[4].metric(
        "Volume",
        f"{metrics.volume:,.0f}" if metrics.volume is not None else "Unavailable",
    )

    if incomplete_bar:
        st.warning(
            "Today's daily bar is incomplete while the NSE session is open. "
            "The latest available price is not a final closing price."
        )
    elif metrics.previous_close is None:
        st.info("At least two daily bars are needed to calculate session changes.")

    if history.fallback_reason:
        st.info(f"Automatic source selection: {history.fallback_reason}")
    if history.coverage_note:
        st.warning(history.coverage_note)

    st.markdown("### Price history")
    st.plotly_chart(
        _build_price_chart(history.frame, chart_type, show_sma20, show_sma50),
        use_container_width=True,
    )
    st.markdown("### Trading volume")
    st.plotly_chart(_build_volume_chart(history.frame), use_container_width=True)
    _render_source_details(history, instrument, last_bar_date)
    _show_disclaimer()


def _instrument_label(instrument: Instrument) -> str:
    return (
        f"{instrument.company_name} · {instrument.exchange} · "
        f"{instrument.yahoo_symbol}"
    )


def _instrument_for_symbol(
    directory: tuple[Instrument, ...], symbol: str
) -> Instrument:
    normalized = symbol.upper()
    for item in directory:
        if normalized in (item.yahoo_symbol, item.alpha_vantage_symbol):
            return item
    return Instrument(
        company_name="",
        exchange=_exchange_from_symbol(normalized),
        instrument_type="Equity",
        yahoo_symbol=normalized,
    )


def _symbol_for_instrument(instrument: Instrument, manual_symbol: str) -> str:
    return manual_symbol.upper() if manual_symbol else instrument.yahoo_symbol


def _exchange_from_symbol(symbol: str) -> str:
    if symbol.endswith(".NS"):
        return "NSE"
    if symbol.endswith(".BO") or symbol.endswith(".BSE"):
        return "BSE"
    return "Unknown"


def _provider_options(
    instrument: Instrument, alpha_key: str | None, symbol: str
) -> tuple[str, ...]:
    options = ["Automatic"]
    if symbol.endswith((".NS", ".BO")):
        options.append("Yahoo Finance")
    if alpha_key and instrument.alpha_vantage_symbol:
        options.append("Alpha Vantage")
    return tuple(options)


def _render_instrument_header(
    instrument: Instrument,
    symbol: str,
    history: HistoricalData | None,
    latest_price: float | None,
    incomplete_bar: bool,
) -> None:
    company = instrument.company_name or symbol
    exchange = instrument.exchange or _exchange_from_symbol(symbol)
    st.markdown(
        f'<div class="sp-overline">{exchange} · {instrument.instrument_type}</div>',
        unsafe_allow_html=True,
    )
    st.markdown(f"## {company}")
    st.caption(f"{symbol} · {exchange}")
    if history is None:
        st.markdown(
            '<span class="sp-badge">HISTORICAL DATA · NOT REAL-TIME</span>',
            unsafe_allow_html=True,
        )
        return

    badge_class = "sp-badge sp-badge--warning" if incomplete_bar else "sp-badge"
    badge = "INCOMPLETE SESSION BAR" if incomplete_bar else "HISTORICAL DAILY DATA"
    st.markdown(
        f'<span class="{badge_class}">{badge}</span> '
        f'<span class="sp-secondary">Source: {history.provider_name}</span>',
        unsafe_allow_html=True,
    )
    if latest_price is not None:
        st.metric(
            "Latest available price · not a live quote",
            format_inr(latest_price),
        )


def _render_change_metric(column, label: str, value: str, change: float | None) -> None:
    color = _change_color(change)
    with column:
        st.markdown(
            f'<div class="sp-metric-label">{label}</div>'
            f'<div class="sp-metric-value" style="color: {color}">{value}</div>',
            unsafe_allow_html=True,
        )


def _change_color(change: float | None) -> str:
    if change is None or change == 0:
        return "#8B9BB1"
    return "#36D6A0" if change > 0 else "#F87171"


def _build_price_chart(
    data: pd.DataFrame,
    chart_type: str,
    show_sma20: bool,
    show_sma50: bool,
) -> go.Figure:
    figure = go.Figure()
    if chart_type == "Candlestick":
        figure.add_trace(
            go.Candlestick(
                x=data.index,
                open=data["Open"],
                high=data["High"],
                low=data["Low"],
                close=data["Close"],
                name="Daily OHLC",
                increasing_line_color="#36D6A0",
                decreasing_line_color="#F87171",
                hoverlabel={"namelength": -1},
            )
        )
    else:
        figure.add_trace(
            go.Scatter(
                x=data.index,
                y=data["Close"],
                mode="lines",
                name="Daily close",
                line={"color": "#36D6A0", "width": 2},
                customdata=data[["Open", "High", "Low", "Volume"]].to_numpy(),
                hovertemplate=(
                    "%{x|%d %b %Y}<br>Open: ₹%{customdata[0]:,.2f}"
                    "<br>High: ₹%{customdata[1]:,.2f}"
                    "<br>Low: ₹%{customdata[2]:,.2f}"
                    "<br>Close: ₹%{y:,.2f}"
                    "<br>Volume: %{customdata[3]:,.0f}<extra></extra>"
                ),
            )
        )

    for window, visible, color in (
        (20, show_sma20, "#78A9FF"),
        (50, show_sma50, "#F6C177"),
    ):
        if visible:
            figure.add_trace(
                go.Scatter(
                    x=data.index,
                    y=data["Close"].rolling(window=window, min_periods=window).mean(),
                    mode="lines",
                    name=f"SMA {window}",
                    line={"color": color, "width": 1.5},
                    connectgaps=False,
                )
            )

    figure.update_layout(
        template="plotly_dark",
        title=f"{chart_type} · INR",
        height=490,
        margin={"l": 22, "r": 22, "t": 55, "b": 24},
        paper_bgcolor="#0B1220",
        plot_bgcolor="#111C2E",
        font={"color": "#F1F5F9"},
        hovermode="x unified",
        xaxis={"title": "Date", "gridcolor": "#263449", "rangeslider_visible": False},
        yaxis={
            "title": "Price (INR)",
            "tickprefix": "₹",
            "tickformat": ",.2f",
            "gridcolor": "#263449",
            "fixedrange": False,
        },
        legend={"orientation": "h", "y": 1.02, "x": 1, "xanchor": "right"},
    )
    return figure


def _build_volume_chart(data: pd.DataFrame) -> go.Figure:
    figure = go.Figure(
        go.Bar(
            x=data.index,
            y=data["Volume"],
            name="Daily volume",
            marker_color="#4B78A8",
            hovertemplate="%{x|%d %b %Y}<br>Volume: %{y:,.0f}<extra></extra>",
        )
    )
    figure.update_layout(
        template="plotly_dark",
        height=220,
        margin={"l": 22, "r": 22, "t": 15, "b": 24},
        paper_bgcolor="#0B1220",
        plot_bgcolor="#111C2E",
        font={"color": "#F1F5F9"},
        xaxis={"title": "Date", "gridcolor": "#263449"},
        yaxis={"title": "Shares", "tickformat": ",.0f", "gridcolor": "#263449"},
        showlegend=False,
    )
    return figure


def _render_source_details(
    history: HistoricalData,
    instrument: Instrument,
    last_bar_date: date | None = None,
) -> None:
    with st.expander("Data source & quality", expanded=False):
        st.write(f"**Provider:** {history.provider_name}")
        st.write(f"**Ticker:** {history.provider_symbol}")
        st.write(f"**Exchange:** {instrument.exchange}")
        st.write(f"**Interval:** Daily")
        st.write(f"**Price treatment:** {history.adjustment_method}")
        st.write(
            f"**Last available trading date:** "
            f"{last_bar_date.isoformat() if last_bar_date else 'Not available'}"
        )
        st.write(
            "**Retrieved:** "
            f"{history.retrieved_at.strftime('%d %b %Y, %I:%M:%S %p IST')}"
        )
        st.write("**Data status:** Historical; not a guaranteed real-time feed.")
        st.write(
            "**Quote / market status:** Unavailable. No intraday quote or official "
            "exchange-session-status source is configured."
        )
        if history.coverage_note:
            st.warning(history.coverage_note)


def _show_disclaimer() -> None:
    st.caption(
        "Historical market data is provided for educational and research purposes. "
        "It may be delayed, incomplete, or subject to provider corrections. "
        "This application does not provide investment advice."
    )
