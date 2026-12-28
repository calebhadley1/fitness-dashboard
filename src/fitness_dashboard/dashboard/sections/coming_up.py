"""The weeks after the one shown."""

import pandas as pd
import streamlit as st

from fitness_dashboard.models.plan import PlannedWeek


def show_coming_up(weeks: list[PlannedWeek]) -> None:
    if not weeks:
        return
    st.subheader("Coming up")
    table = pd.DataFrame(
        {
            "Week of": [f"{week.start:%b} {week.start.day}" for week in weeks],
            "Planned": [f"{week.total:g} h" for week in weeks],
            "Longest run": [f"{week.longest_run_km:g} km" for week in weeks],
            "Note": [week.note for week in weeks],
        }
    )
    st.dataframe(table, hide_index=True)
