"""Totals and trends over all training."""

from datetime import date, timedelta

import pandas as pd

from fitness_dashboard.metrics.week import WeekProgress
from fitness_dashboard.models.plan import PlannedWeek
from fitness_dashboard.sports import SPORTS


class TrainingHistory:
    """All stored activities, seen from today. A multisport race counts once."""

    def __init__(self, activities: pd.DataFrame, today: date) -> None:
        self._activities = _count_races_once(activities)
        self._today = today

    def weekly_hours(self, weeks: int) -> pd.DataFrame:
        """Hours per sport for each of the last `weeks` weeks, with this one. Gaps are zero."""
        this_week = pd.Timestamp(self._today - timedelta(self._today.weekday()))
        index = pd.MultiIndex.from_product(
            [pd.date_range(end=this_week, periods=weeks, freq="7D"), SPORTS],
            names=["week", "sport"],
        )
        hours = self._activities["duration_s"].fillna(0) / 3600
        day = self._days()
        monday = day - pd.to_timedelta(day.dt.day_of_week, unit="D")
        totals = hours.groupby([monday, self._activities["sport"]]).sum()
        totals.index.names = ["week", "sport"]
        return totals.reindex(index, fill_value=0.0).rename("hours").reset_index()

    def rolling_load(self, days: int) -> pd.DataFrame:
        """Training load over the last 7 days, beside the weekly average of the last 28."""
        calendar = pd.date_range(end=pd.Timestamp(self._today), periods=days + 27, freq="D")
        daily = (
            self._activities["training_load"]
            .groupby(self._days())
            .sum()
            .reindex(calendar, fill_value=0.0)
        )
        frame = pd.DataFrame(
            {"Last 7 days": daily.rolling(7).sum(), "4-week average": daily.rolling(28).sum() / 4}
        )
        return frame.tail(days).rename_axis("day").reset_index()

    def balance(self) -> pd.DataFrame:
        """For each sport: recent hours, and how long since the last session."""
        now = pd.Timestamp(self._today)
        # A watch with a wrong clock can date an activity in the future.
        activities = self._activities[self._days() <= now]
        days_ago = (now - activities["started_at"].dt.normalize()).dt.days
        rows = []
        for sport in SPORTS:
            mine = activities["sport"] == sport
            hours = activities["duration_s"].where(mine, 0).fillna(0) / 3600
            rows.append(
                {
                    "sport": sport,
                    "last_7": hours[days_ago < 7].sum(),
                    "weekly_avg": hours[days_ago < 28].sum() / 4,
                    "days_since": int(days_ago[mine].min()) if mine.any() else None,
                }
            )
        return pd.DataFrame(rows)

    def longest_run_km(self, first: date, last: date) -> float | None:
        """The longest run between two days, both included, or None without a recorded distance."""
        activities = self._between(first, last)
        longest = activities.loc[activities["sport"] == "Run", "distance_m"].max()
        return None if pd.isna(longest) else float(longest) / 1000

    def run_limit_km(self) -> float | None:
        """10% more than the longest run of the last 30 days, rounded down to 0.1 km.

        The reason is in knowledge/combining.md.
        """
        longest = self.longest_run_km(self._today - timedelta(29), self._today)
        return None if longest is None else (longest * 1000) * 11 // 1000 / 10

    def week(self, planned: PlannedWeek) -> WeekProgress:
        """The training of one week, to compare with its plan."""
        return WeekProgress(self._between(planned.start, planned.end), planned)

    def _between(self, first: date, last: date) -> pd.DataFrame:
        inside = self._days().between(pd.Timestamp(first), pd.Timestamp(last))
        return self._activities[inside]

    def _days(self) -> pd.Series:
        return self._activities["started_at"].dt.normalize()


def _count_races_once(activities: pd.DataFrame) -> pd.DataFrame:
    """Drop a multisport race's overall record when its legs are there too."""
    start = activities["started_at"]
    end = start + pd.to_timedelta(activities["duration_s"].fillna(0), unit="s")
    legs = start[~activities["is_parent"]]
    counted_by_legs = [
        parent and bool(((legs >= s) & (legs < e)).any())
        for parent, s, e in zip(activities["is_parent"], start, end, strict=True)
    ]
    return activities[~pd.Series(counted_by_legs, index=activities.index, dtype=bool)]
