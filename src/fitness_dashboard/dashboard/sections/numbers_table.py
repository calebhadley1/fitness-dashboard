"""The numbers behind the charts, as tables."""

import pandas as pd
import streamlit as st

from fitness_dashboard import units
from fitness_dashboard.analysis.frames import Recovery, RollingLoad, WeeklyHours
from fitness_dashboard.sports import SPORTS
from fitness_dashboard.store.frames import Frame


def show_numbers(
    hours: Frame[WeeklyHours], load: Frame[RollingLoad], shown: Frame[Recovery]
) -> None:
    with st.expander("See the numbers"):
        table = hours.pivot(
            index=WeeklyHours.week, columns=WeeklyHours.sport, values=WeeklyHours.hours
        )[SPORTS]
        table.index = pd.DatetimeIndex(table.index).strftime("%Y-%m-%d")
        st.caption("Time per week")
        st.dataframe(table.iloc[::-1].map(units.hours))
        st.caption("Load and recovery per day")
        health = [Recovery.day, Recovery.hrv, Recovery.resting_hr, Recovery.sleep_h]
        days = load.merge(shown[health], on=RollingLoad.day, how="left")
        days["day"] = days["day"].dt.strftime("%Y-%m-%d")
        sleep = days.pop("sleep_h").map(units.hours, na_action="ignore")
        st.dataframe(days.round(1).assign(sleep=sleep).iloc[::-1], hide_index=True)
