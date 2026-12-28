"""Daily health values and their averages."""

from datetime import date, timedelta

import pandas as pd

from fitness_dashboard.models.frames import Daily, Frame, Recovery


class RecoveryHistory:
    """The stored days of health data, seen from today."""

    def __init__(self, daily: Frame[Daily], today: date) -> None:
        self._daily = Recovery.validate(
            daily.assign(**{Recovery.sleep_h: daily[Daily.sleep_s] / 3600})
        )
        self._today = today

    def recent_days(self, days: int) -> Frame[Recovery]:
        """The last `days` days. A day without a record in between gets a row without values."""
        recent = self._last(days)
        if recent.empty:
            return recent
        return Recovery.validate(recent.set_index(Recovery.day).asfreq("D").reset_index())

    def average(self, column: str, days: int) -> float | None:
        """The mean of the last `days` days, or None when fewer than half have a value."""
        recent = self._last(days)[column].dropna()
        return float(recent.mean()) if len(recent) * 2 >= days else None

    def _last(self, days: int) -> Frame[Recovery]:
        return self._daily[self._daily[Recovery.day] > pd.Timestamp(self._today - timedelta(days))]
