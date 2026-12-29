"""The season plan, then each race with the recent training for it."""

from datetime import date

import streamlit as st

from fitness_dashboard import config
from fitness_dashboard.analysis import SeasonProgress
from fitness_dashboard.dashboard import data
from fitness_dashboard.dashboard import theme as themes
from fitness_dashboard.dashboard.sections.races import show_races
from fitness_dashboard.dashboard.sections.season import show_season
from fitness_dashboard.planning.plan import Plan
from fitness_dashboard.planning.races import Races


def main() -> None:
    today = date.today()
    try:
        races = config.load_races()
    except config.ConfigError as e:
        st.error(str(e))  # The season works without them.
        races = None
    try:
        plan = config.load_plan()
    except config.ConfigError as e:
        st.error(str(e))  # The races work without it.
        plan = Plan()
    training, synced = data.training(today), data.last_sync()
    theme, season = themes.current(), None
    if plan.weeks:
        synced_on = synced.finished_at.date() if synced else date.min
        season = SeasonProgress(training, plan, today, synced_on)
        show_season(season, (races or Races()).race, synced_on, theme)
    if races is not None:
        st.subheader("Races")
        show_races(races.upcoming(today), data.race_preparation(today), season, today, theme)


if __name__ == "__main__":
    main()
