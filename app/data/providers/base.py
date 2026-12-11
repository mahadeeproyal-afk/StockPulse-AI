"""Shared types for market-data providers."""

from dataclasses import dataclass
from datetime import date, datetime
from typing import Protocol, Sequence

import pandas as pd


class MarketDataError(RuntimeError):
    """A provider could not return usable market data."""


class InvalidTickerError(ValueError):
    """The supplied symbol is not in a supported provider format."""


class ProviderRateLimitError(MarketDataError):
    """The provider rejected a request because of its rate limit."""


@dataclass(frozen=True)
class Instrument:
    company_name: str
    exchange: str
    instrument_type: str
    yahoo_symbol: str
    alpha_vantage_symbol: str | None = None


@dataclass(frozen=True)
class IndexInstrument:
    name: str
    exchange: str
    instrument_type: str
    yahoo_symbol: str


@dataclass(frozen=True)
class ProviderHealth:
    name: str
    configured: bool
    detail: str


@dataclass(frozen=True)
class HistoricalData:
    frame: pd.DataFrame
    retrieved_at: datetime
    provider_name: str
    provider_symbol: str
    adjustment_method: str
    currency: str = "INR"
    interval: str = "1d"
    coverage_note: str | None = None
    fallback_reason: str | None = None


class MarketDataProvider(Protocol):
    name: str

    def fetch_history(
        self, symbol: str, start_date: date, end_date: date
    ) -> pd.DataFrame: ...

    def get_latest_quote(self, symbol: str) -> None: ...

    def search_instruments(self, query: str) -> Sequence[Instrument]: ...

    def health(self) -> ProviderHealth: ...
