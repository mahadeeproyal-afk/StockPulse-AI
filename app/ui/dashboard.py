"""Dashboard page."""

from collections.abc import Callable
from datetime import timedelta
from datetime import datetime

import streamlit as st

from app.data.index_data import fetch_index_history
from app.data.providers.base import InvalidTickerError, MarketDataError
from app.data.symbol_universe import load_index_directory
from app.ui.common import INDIAN_STANDARD_TIME


def render_dashboard(on_navigate: Callable[[str], None]) -> None:
    st.markdown('<div class="sp-overline">INDIA · EQUITY RESEARCH</div>', unsafe_allow_html=True)
    st.markdown("# Market overview")
    st.caption("Your workspace for Indian market research. Early development version.")

    st.markdown("### Benchmark indices")
    index_columns = st.columns(3)
    today = datetime.now(INDIAN_STANDARD_TIME).date()
    for column, index_instrument in zip(index_columns, load_index_directory()):
        with column:
            with st.container(border=True):
                try:
                    history = fetch_index_history(
                        index_instrument.yahoo_symbol,
                        today - timedelta(days=30),
                        today,
                    )
                    if history.frame.empty:
                        st.metric(index_instrument.name, "Unavailable")
                        st.caption(
                            f"{history.provider_name} · no historical bar returned"
                        )
                    else:
                        latest_close = float(history.frame["Close"].iloc[-1])
                        last_date = history.frame.index[-1].date().isoformat()
                        st.metric(index_instrument.name, f"{latest_close:,.2f}")
                        st.caption(
                            f"Historical · {history.provider_name} · "
                            f"last bar {last_date}"
                        )
                except (InvalidTickerError, MarketDataError, ValueError) as exc:
                    st.metric(index_instrument.name, "Unavailable")
                    st.caption(f"Yahoo Finance historical data unavailable: {exc}")

    st.info(
        "Market-data status: Yahoo Finance historical index and equity data may be "
        "available. Index cards are not live, delayed or real-time feeds."
    )

    left_column, right_column = st.columns(2)
    with left_column:
        with st.container(border=True):
            st.markdown("### Watchlist preview")
            st.caption("Watchlists are planned. No symbols or prices are being simulated.")
            st.button(
                "Open Watchlist",
                key="dashboard_watchlist_link",
                icon=":material/bookmarks:",
                on_click=on_navigate,
                args=("Watchlist",),
            )
    with right_column:
        with st.container(border=True):
            st.markdown("### Recent analysis")
            st.caption("Recent research will appear here after analysis history is implemented.")

    st.caption(
        "For educational and research purposes only. This application does not provide "
        "investment advice."
    )
