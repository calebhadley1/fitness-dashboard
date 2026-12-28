"""Training and recovery over time, whatever race it is for."""

from datetime import date

import streamlit as st

from fitness_dashboard import metrics
from fitness_dashboard.dashboard import data
from fitness_dashboard.dashboard import theme as themes
from fitness_dashboard.dashboard.sections.numbers_table import show_numbers
from fitness_dashboard.dashboard.sections.recovery import show_recovery
from fitness_dashboard.dashboard.sections.sports import show_balance
from fitness_dashboard.dashboard.sections.training import show_training

RANGES = {"3 months": 13, "6 months": 26, "1 year": 52}  # In weeks.


def main() -> None:
    today = date.today()
    theme = themes.current()
    activities, daily = data.activities(), data.daily()

    show_balance(metrics.balance(activities, today))

    weeks = RANGES[_chosen_range()]
    hours = metrics.weekly_hours(activities, today, weeks)
    load = metrics.rolling_load(activities, today, weeks * 7)
    shown = metrics.recent_days(daily, today, weeks * 7)

    show_training(hours, load, theme)
    show_recovery(daily, shown, today, theme)
    show_numbers(hours, load, shown)


def _chosen_range() -> str:
    # Streamlit forgets a control when its page is left, so the choice is also kept apart from it.
    state = st.session_state
    if "range_control" not in state:
        state["range_control"] = state.get("range", "3 months")
    state["range"] = st.segmented_control("Show", list(RANGES), required=True, key="range_control")
    return state["range"]


if __name__ == "__main__":
    main()
