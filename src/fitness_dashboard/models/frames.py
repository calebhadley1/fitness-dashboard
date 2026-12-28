"""The tables that pass between modules: their columns, and the type of each.

`Frame[Activities]` is a DataFrame with the columns of `Activities`. Whoever makes a table checks
it with `Activities.validate`, and `Activities.duration_s` is the name of its column.
"""

import numpy as np
import pandas as pd
import pandera.pandas as pa
from pandera import dtypes
from pandera.engines import pandas_engine
from pandera.typing import DataFrame as Frame
from pandera.typing import Index, Series

__all__ = [
    "Activities",
    "Daily",
    "Frame",
    "LongRuns",
    "PartHours",
    "RaceParts",
    "Recovery",
    "RollingLoad",
    "SeasonWeeks",
    "SportBalance",
    "WeeklyHours",
]


@dtypes.immutable
class LocalTime(pandas_engine.DataType):
    """A date and time without a zone, to the microsecond.

    pandera's own type counts nanoseconds, and fails on a year like 2300 from a wrong clock.
    """

    type = np.dtype("datetime64[us]")

    def coerce(self, data_container: pd.Series) -> pd.Series:
        return pd.to_datetime(data_container, format="ISO8601").astype("datetime64[us]")


pandas_engine.Engine.register_dtype(LocalTime, equivalents=[LocalTime.type])


class _Table(pa.DataFrameModel):
    class Config(pa.DataFrameModel.Config):
        strict = True  # No other columns.
        coerce = True  # A column without any value would otherwise not count as numbers.


class Activities(_Table):
    """The stored activities."""

    id: Series[int]
    started_at: Series[LocalTime]
    type: Series[str]
    name: Series[str] = pa.Field(nullable=True)
    duration_s: Series[float] = pa.Field(nullable=True)
    distance_m: Series[float] = pa.Field(nullable=True)
    avg_hr: Series[float] = pa.Field(nullable=True)
    avg_power: Series[float] = pa.Field(nullable=True)
    training_load: Series[float] = pa.Field(nullable=True)
    is_parent: Series[bool]  # The overall record of a multisport race.
    # Garmin's fastest stretch of a run, in seconds. It seems to count pauses.
    fastest_1km_s: Series[float] = pa.Field(nullable=True)
    fastest_10km_s: Series[float] = pa.Field(nullable=True)
    sport: Series[str]


class Daily(_Table):
    """The stored days of health data."""

    day: Series[LocalTime]
    steps: Series[float] = pa.Field(nullable=True)
    resting_hr: Series[float] = pa.Field(nullable=True)
    stress_avg: Series[float] = pa.Field(nullable=True)
    body_battery_high: Series[float] = pa.Field(nullable=True)
    sleep_s: Series[float] = pa.Field(nullable=True)
    sleep_score: Series[float] = pa.Field(nullable=True)
    hrv: Series[float] = pa.Field(nullable=True)
    hrv_low: Series[float] = pa.Field(nullable=True)
    hrv_high: Series[float] = pa.Field(nullable=True)
    vo2_max: Series[float] = pa.Field(nullable=True)


class Recovery(Daily):
    """Daily health with the values we calculate from it."""

    sleep_h: Series[float] = pa.Field(nullable=True)


class WeeklyHours(_Table):
    """A row for each sport in each week."""

    week: Series[LocalTime]  # A Monday.
    sport: Series[str]
    hours: Series[float]


class RollingLoad(_Table):
    """A row for each day. The names of the loads are shown on the page."""

    day: Series[LocalTime]
    last_7_days: Series[float] = pa.Field(alias="Last 7 days")
    four_week_average: Series[float] = pa.Field(alias="4-week average")


class SportBalance(_Table):
    """A row for each sport."""

    sport: Series[str]
    last_7: Series[float]  # Hours.
    weekly_avg: Series[float]  # Hours.
    days_since: Series[float] = pa.Field(nullable=True)  # Empty if the sport was never done.


class PartHours(_Table):
    """Hours for each part of the plan."""

    part: Index[str] = pa.Field(check_name=True)
    planned: Series[float]
    done: Series[float]
    left: Series[float]


class SeasonWeeks(_Table):
    """A row for each week of the plan."""

    week: Series[LocalTime]  # A Monday.
    phase: Series[str]
    note: Series[str]
    planned: Series[float]  # Hours.
    done: Series[float] = pa.Field(nullable=True)  # Empty if the week is ahead or not synced.
    status: Series[str]  # Shown on the page.
    current: Series[bool]  # Today is in this week.


class RaceParts(_Table):
    """A row for each sport of a race. The longest session is empty if there was none lately."""

    sport: Series[str]
    race_km: Series[float]
    longest_km: Series[float] = pa.Field(nullable=True)
    duration_s: Series[float] = pa.Field(nullable=True)  # Of the longest session.
    day: Series[LocalTime] = pa.Field(nullable=True)  # Of the longest session.
    last_day: Series[LocalTime] = pa.Field(nullable=True)  # Empty if the sport was never done.


class LongRuns(_Table):
    """A row for each week of the plan up to a race."""

    week: Series[LocalTime]  # A Monday.
    planned_km: Series[float]
    done_km: Series[float] = pa.Field(nullable=True)  # Empty without a run with a distance.
    status: Series[str]  # Shown on the page.
