"""Today's sessions, and the sessions of a whole week."""

from datetime import date

import pandas as pd
import streamlit as st

from fitness_dashboard.models.races import Race
from fitness_dashboard.models.sessions import PlannedSession, SessionResult, WeekResult


def show_today(week: WeekResult, races: list[Race], today: date) -> None:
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
                st.caption(_outcome(result, today))


def show_sessions(week: WeekResult, today: date) -> None:
    st.subheader("Sessions")
    planned = [result.planned for result in week.sessions]
    table = pd.DataFrame(
        {
            "Day": [f"{session.day:%a}" for session in planned],
            "Session": [session.name for session in planned],
            "Length": [_length(session) for session in planned],
            "What to do": [session.steps for session in planned],
            "Result": [_outcome(result, today) for result in week.sessions],
        }
    )
    st.table(table, hide_index=True)
    st.caption(
        "A session counts as done with at least half its minutes, on any day of the week. "
        "The hours above show what was left out."
    )
    if week.extra:
        extra = ", ".join(f"{t.part} on {t.day:%a}, {t.minutes:.0f} min" for t in week.extra)
        st.caption(f"Beside the sessions: {extra}")


def _length(session: PlannedSession) -> str:
    distance = "" if session.run_km is None else f", up to {session.run_km:g} km"
    return f"{session.minutes} min{distance}"


def _outcome(result: SessionResult, today: date) -> str:
    status = result.status(today)
    if result.done is None:
        return status
    moved = "" if result.done.day == result.planned.day else f" on {result.done.day:%a}"
    return f"{status}{moved}, {result.done.minutes:.0f} min"
