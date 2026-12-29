"""The weeks after the one shown."""

import pandas as pd
import streamlit as st

from fitness_dashboard import units
from fitness_dashboard.planning.plan import PlannedWeek


def show_coming_up(weeks: list[PlannedWeek]) -> None:
    if not weeks:
        return
    st.subheader("Coming up")
    table = pd.DataFrame(
        {
            "Week of": [f"{week.start:%b} {week.start.day}" for week in weeks],
            "Planned": [units.hours(week.total) for week in weeks],
            "Longest run": [units.distance(week.longest_run_km) for week in weeks],
            "Note": [week.note for week in weeks],
        }
    )
    st.dataframe(table, hide_index=True)
