"""The calculated tables: their columns, and the type of each.

`store/frames.py` says how to use them.
"""

import pandera.pandas as pa
from pandera.typing import Index, Series

from fitness_dashboard.store.frames import Daily, LocalTime, Table


class Recovery(Daily):
    """Daily health with the values we calculate from it."""

    sleep_h: Series[float] = pa.Field(nullable=True)


class WeeklyHours(Table):
    """A row for each sport in each week."""

    week: Series[LocalTime]  # A Monday.
    sport: Series[str]
    hours: Series[float]


class RollingLoad(Table):
    """A row for each day. The names of the loads are shown on the page."""

    day: Series[LocalTime]
    last_7_days: Series[float] = pa.Field(alias="Last 7 days")
    four_week_average: Series[float] = pa.Field(alias="4-week average")


class SportBalance(Table):
    """A row for each sport."""

    sport: Series[str]
    last_7: Series[float]  # Hours.
    weekly_avg: Series[float]  # Hours.
    days_since: Series[float] = pa.Field(nullable=True)  # Empty if the sport was never done.


class PartHours(Table):
    """Hours for each part of the plan."""

    part: Index[str] = pa.Field(check_name=True)
    planned: Series[float]
    done: Series[float]
    left: Series[float]


class SeasonWeeks(Table):
    """A row for each week of the plan."""

    week: Series[LocalTime]  # A Monday.
    phase: Series[str]
    note: Series[str]
    planned: Series[float]  # Hours.
    done: Series[float] = pa.Field(nullable=True)  # Empty if the week is ahead or not synced.
    status: Series[str]  # Shown on the page.
    current: Series[bool]  # Today is in this week.


class RaceParts(Table):
    """A row for each sport of a race. The longest session is empty if there was none lately."""

    sport: Series[str]
    race_km: Series[float]
    longest_km: Series[float] = pa.Field(nullable=True)
    duration_s: Series[float] = pa.Field(nullable=True)  # Of the longest session.
    day: Series[LocalTime] = pa.Field(nullable=True)  # Of the longest session.
    last_day: Series[LocalTime] = pa.Field(nullable=True)  # Empty if the sport was never done.


class LongRuns(Table):
    """A row for each week of the plan up to a race."""

    week: Series[LocalTime]  # A Monday.
    planned_km: Series[float]
    done_km: Series[float] = pa.Field(nullable=True)  # Empty without a run with a distance.
    status: Series[str]  # Shown on the page.
