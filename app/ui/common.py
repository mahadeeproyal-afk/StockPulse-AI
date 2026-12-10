"""Shared presentation helpers for the Streamlit pages."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone

import pandas as pd


INDIAN_STANDARD_TIME = timezone(timedelta(hours=5, minutes=30), name="IST")
NSE_SESSION_OPEN = time(9, 15)
NSE_SESSION_CLOSE = time(15, 30)


@dataclass(frozen=True)
class DailyMetrics:
    latest_price: float
    previous_close: float | None
    change: float | None
    change_percent: float | None
    volume: float | None


def format_inr(value: float) -> str:
    """Format a number with Indian digit grouping and two decimal places."""
    sign = "-" if value < 0 else ""
    whole, decimals = f"{abs(value):.2f}".split(".")
    if len(whole) > 3:
        last_three = whole[-3:]
        leading = whole[:-3]
        groups = []
        while leading:
            groups.append(leading[-2:])
            leading = leading[:-2]
        whole = ",".join(reversed(groups)) + "," + last_three
    return f"{sign}₹{whole}.{decimals}"


def calculate_daily_metrics(data: pd.DataFrame) -> DailyMetrics:
    latest = data.iloc[-1]
    latest_close = float(latest["Close"])
    volume_value = latest["Volume"]
    volume = float(volume_value) if pd.notna(volume_value) else None
    if len(data) < 2:
        return DailyMetrics(latest_close, None, None, None, volume)

    previous_close = float(data["Close"].iloc[-2])
    change = latest_close - previous_close
    change_percent = change / previous_close * 100 if previous_close else None
    return DailyMetrics(
        latest_price=latest_close,
        previous_close=previous_close,
        change=change,
        change_percent=change_percent,
        volume=volume,
    )


def is_incomplete_current_session_bar(
    bar_date: date, now: datetime | None = None
) -> bool:
    """Flag today's daily bar while the normal NSE session is still open."""
    current_time = now or datetime.now(INDIAN_STANDARD_TIME)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=INDIAN_STANDARD_TIME)
    else:
        current_time = current_time.astimezone(INDIAN_STANDARD_TIME)
    return (
        bar_date == current_time.date()
        and current_time.weekday() < 5
        and NSE_SESSION_OPEN <= current_time.time() < NSE_SESSION_CLOSE
    )


def index_date_in_ist(index_value) -> date:
    timestamp = pd.Timestamp(index_value)
    if timestamp.tzinfo is not None:
        timestamp = timestamp.tz_convert(INDIAN_STANDARD_TIME)
    return timestamp.date()
