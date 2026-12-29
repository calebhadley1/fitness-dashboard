"""Recent hours and the last session of each sport."""

import pandas as pd
import streamlit as st

from fitness_dashboard import units
from fitness_dashboard.analysis.frames import SportBalance
from fitness_dashboard.store.frames import Frame


def show_balance(balance: Frame[SportBalance]) -> None:
    st.subheader("Balance across sports")
    table = pd.DataFrame(
        {
            "Sport": balance[SportBalance.sport],
            "Last 7 days": balance[SportBalance.last_7].map(units.hours),
            "Weekly average, 4 weeks": balance[SportBalance.weekly_avg].map(units.hours),
            "Last session": balance[SportBalance.days_since].map(_days_ago),
        }
    )
    st.dataframe(table, hide_index=True)


def _days_ago(days: float | None) -> str:
    if pd.isna(days):
        return "Never recorded"
    return {0: "Today", 1: "Yesterday"}.get(int(days), f"{int(days)} days ago")
