"""The overview page. Open it with `fitness-dashboard show`.

It loads the data and puts the sections in order. What a section shows is in `sections/`.
"""

from datetime import date

import streamlit as st

from fitness_dashboard import config, metrics
from fitness_dashboard.dashboard import theme as themes
from fitness_dashboard.dashboard.sections.balance import show_balance
from fitness_dashboard.dashboard.sections.numbers_table import show_numbers
from fitness_dashboard.dashboard.sections.races import show_races
from fitness_dashboard.dashboard.sections.recovery import show_recovery
from fitness_dashboard.dashboard.sections.sync_status import show_sync_status
from fitness_dashboard.dashboard.sections.training import show_training
from fitness_dashboard.storage import Storage

RANGES = {"3 months": 13, "6 months": 26, "1 year": 52}  # In weeks.


def main() -> None:
    st.set_page_config(page_title="Fitness dashboard", layout="wide")
    today = date.today()
    theme = themes.current()
    with Storage(config.DB_PATH) as storage:
        activities, daily, synced = storage.activities(), storage.daily(), storage.last_sync()

    st.title("Training overview")
    if synced is None:
        st.warning("No finished sync yet. Run `fitness-dashboard sync`, then reload.")
        return
    activities = metrics.count_races_once(activities)
    daily = metrics.with_sleep_hours(daily)

    show_sync_status(synced)
    show_races(today)
    show_balance(activities, today)

    weeks = RANGES[st.segmented_control("Show", list(RANGES), default="3 months", required=True)]
    hours = metrics.weekly_hours(activities, today, weeks)
    load = metrics.rolling_load(activities, today, weeks * 7)
    shown = metrics.recent_days(daily, today, weeks * 7)

    show_training(hours, load, theme)
    show_recovery(daily, shown, today, theme)
    show_numbers(hours, load, shown)


if __name__ == "__main__":
    main()
