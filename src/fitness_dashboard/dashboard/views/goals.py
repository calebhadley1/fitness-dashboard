"""The season plan, then each race with the recent training in the sports it needs."""

from datetime import date

import streamlit as st

from fitness_dashboard import config
from fitness_dashboard.dashboard import data
from fitness_dashboard.dashboard import theme as themes
from fitness_dashboard.dashboard.sections.races import show_races
from fitness_dashboard.dashboard.sections.season import show_season
from fitness_dashboard.metrics import SeasonProgress
from fitness_dashboard.models.plan import Plan
from fitness_dashboard.models.races import Races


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
    if plan.weeks:
        synced_on = synced.finished_at.date() if synced else date.min
        season = SeasonProgress(training, plan, today, synced_on)
        show_season(season, (races or Races()).race, synced_on, themes.current())
    if races is not None:
        st.subheader("Races")
        show_races(races.upcoming(today), training.balance(), today)


if __name__ == "__main__":
    main()
