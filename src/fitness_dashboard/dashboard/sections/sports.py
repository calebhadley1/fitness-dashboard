"""Recent hours and the last session of each sport."""

import pandas as pd
import streamlit as st

from fitness_dashboard.models.frames import Frame, SportBalance


def show_balance(balance: Frame[SportBalance]) -> None:
    st.subheader("Balance across sports")
    show_sports(balance)


def show_sports(balance: Frame[SportBalance]) -> None:
    """A table with a row for each sport in `balance`."""
    table = pd.DataFrame(
        {
            "Sport": balance[SportBalance.sport],
            "Last 7 days": balance[SportBalance.last_7].map("{:.1f} h".format),
            "Weekly average, 4 weeks": balance[SportBalance.weekly_avg].map("{:.1f} h".format),
            "Last session": balance[SportBalance.days_since].map(_days_ago),
        }
    )
    st.dataframe(table, hide_index=True)


def _days_ago(days: float | None) -> str:
    if pd.isna(days):
        return "Never recorded"
    return {0: "Today", 1: "Yesterday"}.get(int(days), f"{int(days)} days ago")
