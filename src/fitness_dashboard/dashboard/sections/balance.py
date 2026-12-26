"""Recent hours and the last session of each sport."""

from datetime import date

import pandas as pd
import streamlit as st

from fitness_dashboard import metrics


def show_balance(activities: pd.DataFrame, today: date) -> None:
    rows = metrics.balance(activities, today)
    st.subheader("Balance across sports")
    table = pd.DataFrame(
        {
            "Sport": rows["sport"],
            "Last 7 days": rows["last_7"].map("{:.1f} h".format),
            "Weekly average, 4 weeks": rows["weekly_avg"].map("{:.1f} h".format),
            "Last session": rows["days_since"].map(_days_ago),
        }
    )
    st.dataframe(table, hide_index=True)


def _days_ago(days: float | None) -> str:
    if pd.isna(days):
        return "Never recorded"
    return {0: "Today", 1: "Yesterday"}.get(int(days), f"{int(days)} days ago")
