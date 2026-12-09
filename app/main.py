"""Entry point for the StockPulse AI Streamlit application."""

import streamlit as st


PAGES = (
    "Dashboard",
    "Stock Analysis",
    "Predictions",
    "Model Arena",
    "Portfolio",
)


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
            .stApp {
                background:
                    radial-gradient(ellipse at 12% 0%, #142238 0, transparent 38%),
                    #0b1120;
            }
            [data-testid="stSidebar"] {
                background-color: #0e1728;
                border-right: 1px solid #1e2b40;
            }
            .hero {
                padding: 1.6rem 1.8rem;
                margin: 0.6rem 0 1.4rem;
                border: 1px solid #253650;
                border-radius: 16px;
                background: linear-gradient(115deg, #13243b, #101a2b 72%);
            }
            .eyebrow {
                color: #66d9b2;
                font-size: 0.76rem;
                font-weight: 700;
                letter-spacing: 0.12em;
                text-transform: uppercase;
            }
            .hero h1 {
                margin: 0.4rem 0;
                color: #f2f6fc;
                font-size: 2.25rem;
            }
            .hero p, .metric-card p, .metric-card small {
                color: #a7b5c9;
            }
            .metric-card {
                min-height: 112px;
                padding: 1rem 1.1rem;
                border: 1px solid #253650;
                border-radius: 12px;
                background-color: #111c2e;
            }
            .metric-card p {
                margin: 0;
                font-size: 0.85rem;
            }
            .metric-card h3 {
                margin: 0.65rem 0 0.2rem;
                color: #e8eef8;
                font-size: 1.15rem;
            }
            .section-heading {
                margin: 1.6rem 0 0.6rem;
                color: #e8eef8;
                font-size: 1.2rem;
                font-weight: 650;
            }
            .stCaption {
                color: #91a2ba;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )

    with st.sidebar:
        st.markdown("## 📈 StockPulse AI")
        st.caption("Indian market intelligence")
        page = st.radio("Navigate", PAGES, label_visibility="collapsed")
        st.divider()
        st.caption("Early development version · v0.1.0")

    if page == "Dashboard":
        render_dashboard()
    else:
        render_placeholder(page)


def render_dashboard() -> None:
    st.markdown(
        """
        <section class="hero">
            <div class="eyebrow">Market workspace · Early development</div>
            <h1>Welcome to StockPulse AI</h1>
            <p>
                A growing workspace for Indian equity research.
                Market data is not connected yet.
            </p>
        </section>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="section-heading">Market overview</div>', unsafe_allow_html=True)
    columns = st.columns(3)
    for column, label, detail in zip(
        columns,
        ("NIFTY 50", "SENSEX", "India VIX"),
        ("Index data not connected", "Index data not connected", "Index data not connected"),
    ):
        with column:
            st.markdown(
                f"""
                <div class="metric-card">
                    <p>{label}</p>
                    <h3>Not connected</h3>
                    <small>{detail}</small>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown('<div class="section-heading">Your workspace</div>', unsafe_allow_html=True)
    st.info(
        "Use the navigation menu to explore the sections planned for StockPulse AI. "
        "Features will be added in small, testable milestones."
    )
    st.caption(
        "For learning and software development only. This application does not provide "
        "investment advice."
    )


def render_placeholder(page: str) -> None:
    st.title(page)
    st.info(
        f"{page} is planned, but is not available in this early development version yet."
    )
    if page == "Predictions":
        st.warning(
            "**Risk disclaimer:** Predictions are not available. Future features will be "
            "experimental and are not investment advice. Never make financial decisions "
            "based only on model outputs."
        )


if __name__ == "__main__":
    main()
