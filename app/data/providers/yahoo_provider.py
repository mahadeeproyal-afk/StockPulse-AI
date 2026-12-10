"""Yahoo Finance history provider via yfinance."""

import logging
from datetime import date, datetime, time, timedelta

import pandas as pd
import yfinance as yf

from app.data.providers.base import (
    Instrument,
    MarketDataError,
    ProviderHealth,
    ProviderRateLimitError,
)


logger = logging.getLogger(__name__)


class YahooFinanceProvider:
    name = "Yahoo Finance"
    adjustment_method = "Adjusted OHLC (yfinance auto_adjust=True)"

    def fetch_history(
        self, symbol: str, start_date: date, end_date: date
    ) -> pd.DataFrame:
        try:
            return yf.Ticker(symbol).history(
                start=datetime.combine(start_date, time.min),
                end=datetime.combine(end_date + timedelta(days=1), time.min),
                interval="1d",
                auto_adjust=True,
                actions=False,
            )
        except yf.exceptions.YFRateLimitError as exc:
            logger.warning("Yahoo Finance rate limit reached for ticker %s", symbol)
            raise ProviderRateLimitError(
                "Yahoo Finance rate limit reached. Wait a few minutes before trying again."
            ) from exc
        except Exception as exc:
            logger.exception("Yahoo Finance history request failed for ticker %s", symbol)
            raise MarketDataError(
                "Could not retrieve historical data from Yahoo Finance. "
                "Check your connection and try again."
            ) from exc

    def get_latest_quote(self, symbol: str) -> None:
        return None

    def search_instruments(self, query: str) -> tuple[Instrument, ...]:
        return ()

    def health(self) -> ProviderHealth:
        return ProviderHealth(
            name=self.name,
            configured=True,
            detail="Historical daily data is available when Yahoo Finance responds.",
        )
