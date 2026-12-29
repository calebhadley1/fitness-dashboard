"""Planned and done hours for one week, and the longest run."""

from datetime import date

import pandas as pd
import streamlit as st

from fitness_dashboard import units
from fitness_dashboard.analysis import TrainingHistory
from fitness_dashboard.analysis.frames import PartHours
from fitness_dashboard.planning.plan import PlannedWeek
from fitness_dashboard.store.frames import Frame

CLOSE_ENOUGH = 5 / 60  # Hours. A session a few minutes short still counts as done.


def show_week(training: TrainingHistory, week: PlannedWeek, today: date) -> None:
    done = training.week(week)
    _tiles(training, week, done.done_of_plan(), today)
    _table(done.hours(), over=week.end < today)
    unplanned = done.unplanned_hours()
    if len(unplanned):
        listed = ", ".join(
            f"{str(t).replace('_', ' ')} {units.hours(h)}" for t, h in unplanned.items()
        )
        st.caption(f"Not in the plan: {listed}")
    st.caption("Class counts every activity saved as HIIT or indoor cardio.")


def _tiles(training: TrainingHistory, week: PlannedWeek, done: float, today: date) -> None:
    hours, time, run = st.columns(3)
    hours.metric(f"Done, {units.hours(week.total)} planned", units.hours(done), border=True)
    if today < week.start:
        time.metric("Starts in", _days((week.start - today).days), border=True)
    elif today > week.end:
        time.metric("Days left", "Week over", border=True)
    else:
        left = (week.end - today).days + 1
        time.metric("Days left, with today", _days(left), border=True)

    longest = training.longest_run_km(week.start, week.end)
    ran = "No distance yet" if longest is None else units.distance(longest)
    run.metric(f"Longest run, {units.distance(week.longest_run_km)} planned", ran, border=True)
    if week.start <= today <= week.end:
        limit = training.run_limit_km()
        run.caption(
            "No run with a distance in the last 30 days, so there is no limit to show."
            if limit is None
            else f"Limit for your next run: {units.distance(limit)}, "
            "10% above your longest run of the last 30 days."
        )


def _table(progress: Frame[PartHours], *, over: bool) -> None:
    shown = progress[(progress[PartHours.planned] > 0) | (progress[PartHours.done] > 0)]
    share = (
        shown[PartHours.done] / shown[PartHours.planned].where(shown[PartHours.planned] > 0)
    ).clip(upper=1)
    table = pd.DataFrame(
        {
            "Sport": shown.index,
            "Progress": (share * 100).to_numpy(),
            "Done": shown[PartHours.done].map(units.hours).to_numpy(),
            "Planned": shown[PartHours.planned].map(units.hours).to_numpy(),
            "Short by" if over else "Left": shown[PartHours.left].map(_left).to_numpy(),
        }
    )
    bar = st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%", color="blue")
    st.dataframe(table, hide_index=True, column_config={"Progress": bar})


def _left(hours: float) -> str:
    return "Done" if hours < CLOSE_ENOUGH else units.hours(hours)


def _days(days: int) -> str:
    return "1 day" if days == 1 else f"{days} days"
