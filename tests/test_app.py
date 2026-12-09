from pathlib import Path

from streamlit.testing.v1 import AppTest


APP_PATH = Path(__file__).resolve().parents[1] / "app" / "main.py"


def test_dashboard_loads_without_market_data() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()

    assert not app.exception
    assert any("Welcome to StockPulse AI" in item.value for item in app.markdown)
    assert any("Not connected" in item.value for item in app.markdown)


def test_predictions_navigation_shows_disclaimer() -> None:
    app = AppTest.from_file(str(APP_PATH)).run()
    app.sidebar.radio[0].set_value("Predictions").run()

    assert not app.exception
    assert app.title[0].value == "Predictions"
    assert any("Risk disclaimer" in item.value for item in app.warning)
