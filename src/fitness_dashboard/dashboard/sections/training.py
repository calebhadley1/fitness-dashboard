"""Weekly hours beside training load."""

import streamlit as st

from fitness_dashboard.analysis.frames import RollingLoad, WeeklyHours
from fitness_dashboard.dashboard.charts.common import show
from fitness_dashboard.dashboard.charts.hours import hours_chart
from fitness_dashboard.dashboard.charts.load import load_chart
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.store.frames import Frame


def show_training(hours: Frame[WeeklyHours], load: Frame[RollingLoad], theme: Theme) -> None:
    left, right = st.columns(2)
    with left:
        st.subheader("Weekly hours")
        st.caption("The last bar is this week so far.")
        show(hours_chart(hours, theme), theme, 300)
    with right:
        st.subheader("Training load")
        st.caption(
            "Added up here from Garmin's load for each activity: the last 7 days, "
            "and the weekly average of the last 28."
        )
        show(load_chart(load, theme), theme, 300)
