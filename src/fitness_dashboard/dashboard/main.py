"""The frame around every page: navigation, title, sync button and sync status.

Open it with `fitness-dashboard show`.
"""

import streamlit as st

from fitness_dashboard.dashboard import data
from fitness_dashboard.dashboard.sections.sync_button import show_sync_button, show_sync_failure
from fitness_dashboard.dashboard.sections.sync_status import show_sync_status


def main() -> None:
    st.set_page_config(page_title="Fitness dashboard", layout="wide")
    page = st.navigation(
        [
            st.Page("views/this_week.py", title="This week", default=True),
            st.Page("views/goals.py", title="Goals"),
            st.Page("views/metrics.py", title="Metrics"),
        ],
        position="top",
    )
    title, button = st.columns([3, 2], vertical_alignment="center")
    title.title(page.title)
    with button, st.container(horizontal=True, horizontal_alignment="right"):
        show_sync_button()
    show_sync_failure()
    synced = data.last_sync()
    if synced is None:
        st.warning(
            "No finished sync yet. Press Sync now to get your data from Garmin. "
            "The first sync gets every activity and a year of health data."
        )
        return
    # On every page, so that a failed or old sync is always visible.
    show_sync_status(synced)
    page.run()


if __name__ == "__main__":
    main()
