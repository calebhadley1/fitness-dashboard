"""A button that downloads a week's workouts for the watch."""

from datetime import UTC, date, datetime

import streamlit as st

from fitness_dashboard.export.workouts import WorkoutExport
from fitness_dashboard.planning.sessions import PlannedSession


def show_export(planned: list[PlannedSession], monday: date) -> None:
    """Nothing if no session of the week has a workout."""
    if not any(session.workout for session in planned):
        return
    st.download_button(
        "Export workouts for the watch",
        # Called when the button is clicked.
        data=lambda: WorkoutExport(planned, datetime.now(UTC)).zipped(),
        file_name=f"workouts-{monday}.zip",
        mime="application/zip",
        on_click="ignore",  # Nothing on the page changes.
    )
    st.caption("Unzip it, then copy the files to GARMIN/NewFiles on the watch, over USB.")
