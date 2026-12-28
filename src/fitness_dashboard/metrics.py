"""The numbers behind the pages. Plain functions of the stored data."""

from collections.abc import Collection
from datetime import date, timedelta

import pandas as pd

from fitness_dashboard.models.plan import PlannedWeek
from fitness_dashboard.models.sessions import (
    PARTS,
    Part,
    PlannedSession,
    SessionResult,
    Training,
    WeekResult,
)
from fitness_dashboard.sports import CLASS_TYPES, SPORTS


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


def week_progress(activities: pd.DataFrame, week: PlannedWeek) -> pd.DataFrame:
    """Planned and done hours for each part of the plan."""
    mine = _during(activities, week)
    hours = mine["duration_s"].fillna(0) / 3600
    done = hours.groupby(_part(mine)).sum().reindex(PARTS, fill_value=0.0)
    planned = pd.Series(week.hours).reindex(PARTS)
    left = (planned - done).clip(lower=0)
    return pd.DataFrame({"planned": planned, "done": done, "left": left}).rename_axis("part")


def unplanned_hours(activities: pd.DataFrame, week: PlannedWeek) -> pd.Series:
    """Hours of each activity type that the plan has no place for."""
    mine = _during(activities, week)
    other = mine[~_part(mine).isin(PARTS)]
    return (other["duration_s"].fillna(0) / 3600).groupby(other["type"]).sum()


def session_results(
    activities: pd.DataFrame,
    week: PlannedWeek,
    planned: list[PlannedSession],
    race_days: Collection[date] = (),
) -> WeekResult:
    """What was done for each session, on its own day or on another day that week.

    A race fills no session planned for another day.
    """
    left = _training_per_day(_during(activities, week))
    pairs = [
        (session, training)
        for session in planned
        for training in left
        if session.part == training.part
        and (session.day == training.day or training.day not in race_days)
    ]
    done: dict[PlannedSession, Training] = {}
    for session, training in sorted(pairs, key=lambda pair: _mismatch(*pair)):
        if session not in done and training in left:
            done[session] = training
            left.remove(training)
    return WeekResult(
        sessions=[SessionResult(session, done.get(session)) for session in planned],
        extra=[training for training in left if training.day not in race_days],
        race=[training for training in left if training.day in race_days],
    )


def _mismatch(session: PlannedSession, training: Training) -> tuple[int, int, float]:
    """How badly they fit. The best pairs are matched first.

    Less than planned on the right day is a session cut short. More than twice as much is more
    likely another session that was moved.
    """
    days = abs((training.day - session.day).days)
    too_long = training.minutes > 2 * session.minutes
    too_short = training.minutes * 2 < session.minutes
    if days == 0:
        rank = 2 if too_long else 0
    else:
        rank = 3 if too_long or too_short else 1
    return rank, days, abs(training.minutes - session.minutes)


def _training_per_day(activities: pd.DataFrame) -> list[Training]:
    """Together per day, so a warm-up recorded on its own is not taken for the session."""
    timed = activities.dropna(subset="duration_s")
    minutes: dict[tuple[Part, date], float] = {}
    for part, start, seconds in zip(
        _part(timed), timed["started_at"], timed["duration_s"], strict=True
    ):
        if part in PARTS:
            key = (part, start.date())
            minutes[key] = minutes.get(key, 0) + seconds / 60
    return [Training(part, day, total) for (part, day), total in minutes.items()]


def longest_run_km(activities: pd.DataFrame, first: date, last: date) -> float | None:
    """The longest run between two days, both included, or None without a recorded distance."""
    day = activities["started_at"].dt.normalize()
    mine = (activities["sport"] == "Run") & day.between(pd.Timestamp(first), pd.Timestamp(last))
    longest = activities.loc[mine, "distance_m"].max()
    return None if pd.isna(longest) else float(longest) / 1000


def run_limit_km(activities: pd.DataFrame, today: date) -> float | None:
    """10% more than the longest run of the last 30 days, rounded down to 0.1 km.

    The reason is in knowledge/combining.md.
    """
    longest = longest_run_km(activities, today - timedelta(29), today)
    return None if longest is None else (longest * 1000) * 11 // 1000 / 10


def _during(activities: pd.DataFrame, week: PlannedWeek) -> pd.DataFrame:
    return activities[_monday(activities["started_at"]) == pd.Timestamp(week.start)]


def _part(activities: pd.DataFrame) -> pd.Series:
    """The part of the plan each activity counts for. "Other" has none."""
    return activities["sport"].mask(activities["type"].isin(CLASS_TYPES), "Class")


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
