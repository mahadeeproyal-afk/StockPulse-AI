"""Market data access for StockPulse AI."""

from app.data.index_data import fetch_index_history, normalize_index_symbol

__all__ = ("fetch_index_history", "normalize_index_symbol")
