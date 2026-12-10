"""Dashboard page."""

from collections.abc import Callable

import streamlit as st


def render_dashboard(on_navigate: Callable[[str], None]) -> None:
    st.markdown('<div class="sp-overline">INDIA · EQUITY RESEARCH</div>', unsafe_allow_html=True)
    st.markdown("# Market overview")
    st.caption("Your workspace for Indian market research. Early development version.")

    st.markdown("### Benchmark indices")
    index_columns = st.columns(3)
    for column, index_name in zip(index_columns, ("NIFTY 50", "SENSEX", "India VIX")):
        with column:
            with st.container(border=True):
                st.metric(index_name, "Not connected")
                st.caption("No index-data provider is configured.")

    st.info(
        "Market-data status: Yahoo Finance historical equities are available in Stock "
        "Analysis. Index values and real-time feeds are not connected."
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
