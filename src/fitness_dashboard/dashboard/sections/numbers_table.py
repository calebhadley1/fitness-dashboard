"""The numbers behind the charts, as tables."""

import pandas as pd
import streamlit as st

from fitness_dashboard.sports import SPORTS


def show_numbers(hours: pd.DataFrame, load: pd.DataFrame, shown: pd.DataFrame) -> None:
    with st.expander("See the numbers"):
        table = hours.pivot(index="week", columns="sport", values="hours")[SPORTS]
        table.index = pd.DatetimeIndex(table.index).strftime("%Y-%m-%d")
        st.caption("Hours per week")
        st.dataframe(table.iloc[::-1].round(1))
        st.caption("Load and recovery per day")
        days = load.merge(shown[["day", "hrv", "resting_hr", "sleep_h"]], on="day", how="left")
        days["day"] = days["day"].dt.strftime("%Y-%m-%d")
        st.dataframe(days.iloc[::-1].round(1), hide_index=True)
