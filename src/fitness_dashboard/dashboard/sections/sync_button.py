"""A button that fetches new data from Garmin."""

import subprocess
import sys

import streamlit as st

# The same command as in the terminal, in its own process. The dashboard never calls Garmin.
COMMAND = [sys.executable, "-m", "fitness_dashboard.cli", "sync"]
RUNNING = "sync_running"
FAILURE = "sync_failure"
SHOWN_LINES = 5  # The end of the output says what went wrong.


def show_sync_button() -> None:
    running = st.session_state.get(RUNNING, False)
    # Disabled while it runs, so that a second click doesn't start another sync.
    st.button("Sync now", key="sync_now", on_click=_start, disabled=running)
    if running:
        with st.spinner("Getting new data from Garmin", show_time=True):
            _sync()
        st.rerun()  # Shows the new data, and the button again.


def show_sync_failure() -> None:
    """What went wrong in the last sync started here, if it failed."""
    if failure := st.session_state.get(FAILURE):
        st.error("The sync failed. Your stored data is still here.")
        st.code(failure, language=None, wrap_lines=True)


def _start() -> None:
    st.session_state[RUNNING] = True
    st.session_state.pop(FAILURE, None)


def _sync() -> None:
    try:
        done = subprocess.run(COMMAND, capture_output=True, text=True)
        if done.returncode != 0:
            lines = done.stderr.strip().splitlines()[-SHOWN_LINES:]
            st.session_state[FAILURE] = "\n".join(lines) or f"Exit status {done.returncode}"
    finally:
        st.session_state[RUNNING] = False
