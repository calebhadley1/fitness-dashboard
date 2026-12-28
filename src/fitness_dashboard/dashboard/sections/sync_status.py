"""When the data was synced, and what to know about it."""

from datetime import datetime, timedelta

import streamlit as st

from fitness_dashboard.models.results import LastSync

STALE_AFTER = timedelta(hours=36)


def show_sync_status(synced: LastSync) -> None:
    st.caption(f"Synced {synced.finished_at:%b %d, %Y at %H:%M}")
    for problem in synced.problems:
        st.warning(problem)
    if datetime.now() - synced.finished_at > STALE_AFTER:
        st.warning("This data is more than a day old. Run `fitness-dashboard sync` to refresh it.")
