"""Recent hours and the last session of each sport."""

import pandas as pd
import streamlit as st


def show_balance(balance: pd.DataFrame) -> None:
    st.subheader("Balance across sports")
    show_sports(balance)


def show_sports(balance: pd.DataFrame) -> None:
    """A table with a row for each sport in `balance`, which comes from `metrics.balance`."""
    table = pd.DataFrame(
        {
            "Sport": balance["sport"],
            "Last 7 days": balance["last_7"].map("{:.1f} h".format),
            "Weekly average, 4 weeks": balance["weekly_avg"].map("{:.1f} h".format),
            "Last session": balance["days_since"].map(_days_ago),
        }
    )
    st.dataframe(table, hide_index=True)


def _days_ago(days: float | None) -> str:
    if pd.isna(days):
        return "Never recorded"
    return {0: "Today", 1: "Yesterday"}.get(int(days), f"{int(days)} days ago")
