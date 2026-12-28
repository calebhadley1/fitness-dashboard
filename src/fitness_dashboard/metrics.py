"""The numbers behind the pages. Plain functions of the stored data."""

from datetime import date, timedelta

import pandas as pd

from fitness_dashboard.sports import SPORTS


def _monday(days: pd.Series) -> pd.Series:
    return days.dt.normalize() - pd.to_timedelta(days.dt.day_of_week, unit="D")


def count_races_once(activities: pd.DataFrame) -> pd.DataFrame:
    """Drop a multisport race's overall record when its legs are there too."""
    start = activities["started_at"]
    end = start + pd.to_timedelta(activities["duration_s"].fillna(0), unit="s")
    legs = start[~activities["is_parent"]]
    counted_by_legs = [
        parent and bool(((legs >= s) & (legs < e)).any())
        for parent, s, e in zip(activities["is_parent"], start, end, strict=True)
    ]
    return activities[~pd.Series(counted_by_legs, index=activities.index, dtype=bool)]


def weekly_hours(activities: pd.DataFrame, today: date, weeks: int) -> pd.DataFrame:
    """Hours per sport for each of the last `weeks` weeks, this one included. Gaps are zero."""
    this_week = pd.Timestamp(today - timedelta(today.weekday()))
    index = pd.MultiIndex.from_product(
        [pd.date_range(end=this_week, periods=weeks, freq="7D"), SPORTS], names=["week", "sport"]
    )
    hours = activities["duration_s"].fillna(0) / 3600
    totals = hours.groupby([_monday(activities["started_at"]), activities["sport"]]).sum()
    totals.index.names = ["week", "sport"]
    return totals.reindex(index, fill_value=0.0).rename("hours").reset_index()


def rolling_load(activities: pd.DataFrame, today: date, days: int) -> pd.DataFrame:
    """Training load over the last 7 days, beside the weekly average of the last 28."""
    calendar = pd.date_range(end=pd.Timestamp(today), periods=days + 27, freq="D")
    daily = (
        activities["training_load"]
        .groupby(activities["started_at"].dt.normalize())
        .sum()
        .reindex(calendar, fill_value=0.0)
    )
    frame = pd.DataFrame(
        {"Last 7 days": daily.rolling(7).sum(), "4-week average": daily.rolling(28).sum() / 4}
    )
    return frame.tail(days).rename_axis("day").reset_index()


def balance(activities: pd.DataFrame, today: date) -> pd.DataFrame:
    """For each sport: recent hours, and how long since the last session."""
    now = pd.Timestamp(today)
    # A watch with a wrong clock can date an activity in the future.
    activities = activities[activities["started_at"].dt.normalize() <= now]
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


def with_sleep_hours(daily: pd.DataFrame) -> pd.DataFrame:
    return daily.assign(sleep_h=daily["sleep_s"] / 3600)


def recent_days(daily: pd.DataFrame, today: date, days: int) -> pd.DataFrame:
    """The last `days` days. A day without a record in between gets a row without values."""
    recent = daily[daily["day"] > pd.Timestamp(today - timedelta(days))]
    return recent.set_index("day").asfreq("D").reset_index() if len(recent) else recent


def recent_average(daily: pd.DataFrame, column: str, today: date, days: int) -> float | None:
    """The mean of the last `days` days, or None when fewer than half have a value."""
    recent = daily.loc[daily["day"] > pd.Timestamp(today - timedelta(days)), column].dropna()
    return float(recent.mean()) if len(recent) * 2 >= days else None
