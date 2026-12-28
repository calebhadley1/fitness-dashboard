"""The frame around every page: navigation, title and sync status.

Open it with `fitness-dashboard show`.
"""

import streamlit as st

from fitness_dashboard.dashboard import data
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
    st.title(page.title)
    synced = data.last_sync()
    if synced is None:
        st.warning("No finished sync yet. Run `fitness-dashboard sync`, then reload.")
        return
    # On every page, so that a failed or old sync is always visible.
    show_sync_status(synced)
    page.run()


if __name__ == "__main__":
    main()
