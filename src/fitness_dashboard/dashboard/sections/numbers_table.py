"""The numbers behind the charts, as tables."""

import pandas as pd
import streamlit as st

from fitness_dashboard.models.frames import Frame, Recovery, RollingLoad, WeeklyHours
from fitness_dashboard.sports import SPORTS


def show_numbers(
    hours: Frame[WeeklyHours], load: Frame[RollingLoad], shown: Frame[Recovery]
) -> None:
    with st.expander("See the numbers"):
        table = hours.pivot(
            index=WeeklyHours.week, columns=WeeklyHours.sport, values=WeeklyHours.hours
        )[SPORTS]
        table.index = pd.DatetimeIndex(table.index).strftime("%Y-%m-%d")
        st.caption("Hours per week")
        st.dataframe(table.iloc[::-1].round(1))
        st.caption("Load and recovery per day")
        health = [Recovery.day, Recovery.hrv, Recovery.resting_hr, Recovery.sleep_h]
        days = load.merge(shown[health], on=RollingLoad.day, how="left")
        days["day"] = days["day"].dt.strftime("%Y-%m-%d")
        st.dataframe(days.iloc[::-1].round(1), hide_index=True)
