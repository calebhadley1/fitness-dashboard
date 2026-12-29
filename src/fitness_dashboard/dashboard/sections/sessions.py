"""Today's sessions, and the sessions of a whole week."""

from datetime import date

import pandas as pd
import streamlit as st

from fitness_dashboard import units
from fitness_dashboard.analysis.matching import SessionResult, WeekResult
from fitness_dashboard.planning.races import Race
from fitness_dashboard.planning.sessions import PlannedSession


def show_today(
    week: WeekResult, races: list[Race], today: date, synced_on: date, run_limit_km: float | None
) -> None:
    st.subheader(f"Today, {today:%A}")
    for race in races:
        st.info(f"Race day: {race.name}")
    sessions = [result for result in week.sessions if result.planned.day == today]
    if not sessions and not races:
        st.info("Rest day. Nothing is planned.")
    for result in sessions:
        with st.container(border=True):
            st.markdown(f"**{result.planned.name}**, {_length(result.planned)}")
            if result.planned.steps:
                st.markdown(result.planned.steps)
            if result.done:
                st.caption(_outcome(result, today, synced_on))
            elif run_limit_km is not None and (result.planned.run_km or 0) > run_limit_km:
                st.warning(
                    f"This is above your limit of {units.distance(run_limit_km)}, "
                    "10% more than your longest run of the last 30 days."
                )


def show_sessions(week: WeekResult, today: date, synced_on: date) -> None:
    st.subheader("Sessions")
    planned = [result.planned for result in week.sessions]
    table = pd.DataFrame(
        {
            "Day": [f"{session.day:%a}" for session in planned],
            "Session": [session.name for session in planned],
            "Length": [_length(session) for session in planned],
            "What to do": [session.steps for session in planned],
            "Result": [_outcome(result, today, synced_on) for result in week.sessions],
        }
    )
    st.table(table, hide_index=True)
    st.caption(
        "A session counts as done with at least half its time, on any day of the week. "
        "The times above show what was left out."
    )
    for label, trainings in (("Beside the sessions", week.extra), ("Race day", week.race)):
        if trainings:
            listed = "; ".join(
                f"{t.part} on {t.day:%a}, {units.minutes(t.minutes)}" for t in trainings
            )
            st.caption(f"{label}: {listed}")


def _length(session: PlannedSession) -> str:
    distance = "" if session.run_km is None else f", up to {units.distance(session.run_km)}"
    return f"{units.minutes(session.minutes)}{distance}"


def _outcome(result: SessionResult, today: date, synced_on: date) -> str:
    status = result.status(today, synced_on)
    if result.done is None:
        return status
    moved = "" if result.done.day == result.planned.day else f" on {result.done.day:%a}"
    return f"{status}{moved}, {units.minutes(result.done.minutes)}"
