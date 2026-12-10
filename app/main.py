"""Entry point for the StockPulse AI Streamlit application."""

import streamlit as st

from app.ui.dashboard import render_dashboard
from app.ui.stock_analysis import render_stock_analysis


ACTIVE_PAGE_KEY = "active_page"
NAVIGATION = (
    ("Dashboard", ":material/dashboard:"),
    ("Stock Analysis", ":material/show_chart:"),
    ("Predictions", ":material/psychology:"),
    ("Model Arena", ":material/science:"),
    ("Portfolio", ":material/account_balance_wallet:"),
    ("Watchlist", ":material/bookmarks:"),
    ("Settings", ":material/settings:"),
)
PAGE_NAMES = tuple(label for label, _ in NAVIGATION)


def set_active_page(page: str) -> None:
    if page not in PAGE_NAMES:
        raise ValueError(f"Unknown page: {page}")
    st.session_state[ACTIVE_PAGE_KEY] = page


def main() -> None:
    st.set_page_config(
        page_title="StockPulse AI",
        page_icon="📈",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(
        """
        <style>
            .sp-overline {
                color: #8B9BB1;
                font-size: 0.72rem;
                font-weight: 700;
                letter-spacing: 0.12em;
                margin-bottom: 0.2rem;
            }
            .sp-secondary {
                color: #8B9BB1;
                font-size: 0.86rem;
            }
            .sp-badge {
                background: #17263B;
                border: 1px solid #263449;
                border-radius: 999px;
                color: #36D6A0;
                display: inline-block;
                font-size: 0.7rem;
                font-weight: 700;
                letter-spacing: 0.06em;
                padding: 0.26rem 0.65rem;
            }
            .sp-badge--warning {
                background: #3B2E13;
                border-color: #8A6A22;
                color: #FBBF24;
            }
            .sp-section-note {
                color: #8B9BB1;
                font-size: 0.82rem;
            }
            .sp-metric-label {
                color: #8B9BB1;
                font-size: 0.875rem;
                line-height: 1.25;
            }
            .sp-metric-value {
                font-size: 1.75rem;
                font-weight: 600;
                line-height: 1.2;
                margin-top: 0.25rem;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )

    if ACTIVE_PAGE_KEY not in st.session_state:
        st.session_state[ACTIVE_PAGE_KEY] = NAVIGATION[0][0]

    with st.sidebar:
        st.markdown("### :material/monitoring: StockPulse AI")
        st.caption("INDIAN MARKET RESEARCH")
        st.divider()
        for label, icon in NAVIGATION:
            st.button(
                label,
                icon=icon,
                key=f"navigation_{label.lower().replace(' ', '_')}",
                type="primary" if st.session_state[ACTIVE_PAGE_KEY] == label else "secondary",
                use_container_width=True,
                on_click=set_active_page,
                args=(label,),
            )
        st.divider()
        st.caption("Early development · v0.2.1")

    page = st.session_state[ACTIVE_PAGE_KEY]
    if page == "Dashboard":
        render_dashboard(set_active_page)
    elif page == "Stock Analysis":
        render_stock_analysis()
    elif page == "Predictions":
        render_placeholder(page)
    elif page == "Model Arena":
        render_placeholder(page)
    elif page == "Portfolio":
        render_placeholder(page)
    elif page == "Watchlist":
        render_placeholder(page)
    else:
        render_placeholder("Settings")


def render_placeholder(page: str) -> None:
    st.markdown('<div class="sp-overline">WORKSPACE</div>', unsafe_allow_html=True)
    st.markdown(f"## {page}")
    st.info(f"{page} is planned and is not available in this development version.")
    if page == "Predictions":
        st.warning(
            "**Risk disclaimer:** Predictions are not available. Future outputs will be "
            "experimental and are not investment advice. Never make financial decisions "
            "based only on model outputs."
        )


if __name__ == "__main__":
    main()
