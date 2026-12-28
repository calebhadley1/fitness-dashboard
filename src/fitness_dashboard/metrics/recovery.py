"""Daily health values and their averages."""

from datetime import date, timedelta

import pandas as pd


class RecoveryHistory:
    """The stored days of health data, seen from today."""

    def __init__(self, daily: pd.DataFrame, today: date) -> None:
        self._daily = daily.assign(sleep_h=daily["sleep_s"] / 3600)
        self._today = today

    def recent_days(self, days: int) -> pd.DataFrame:
        """The last `days` days. A day without a record in between gets a row without values."""
        recent = self._last(days)
        return recent.set_index("day").asfreq("D").reset_index() if len(recent) else recent

    def average(self, column: str, days: int) -> float | None:
        """The mean of the last `days` days, or None when fewer than half have a value."""
        recent = self._last(days)[column].dropna()
        return float(recent.mean()) if len(recent) * 2 >= days else None

    def _last(self, days: int) -> pd.DataFrame:
        return self._daily[self._daily["day"] > pd.Timestamp(self._today - timedelta(days))]
