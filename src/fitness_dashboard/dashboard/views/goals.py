"""The races, and the recent training in the sports each one needs."""

from datetime import date

import streamlit as st

from fitness_dashboard import config, metrics
from fitness_dashboard.dashboard import data
from fitness_dashboard.dashboard.sections.races import show_races


def main() -> None:
    today = date.today()
    try:
        races = config.load_races().upcoming(today)
    except config.ConfigError as e:
        st.error(str(e))
        return
    show_races(races, metrics.balance(data.activities(), today), today)


if __name__ == "__main__":
    main()
