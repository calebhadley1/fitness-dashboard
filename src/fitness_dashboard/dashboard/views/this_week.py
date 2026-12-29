"""The plan for a week, beside what was done."""

from datetime import date

import streamlit as st

from fitness_dashboard import config
from fitness_dashboard.dashboard import data
from fitness_dashboard.dashboard.sections.coming_up import show_coming_up
from fitness_dashboard.dashboard.sections.export import show_export
from fitness_dashboard.dashboard.sections.sessions import show_sessions, show_today
from fitness_dashboard.dashboard.sections.week_picker import pick_week
from fitness_dashboard.dashboard.sections.week_progress import show_week
from fitness_dashboard.planning.races import Races


def main() -> None:
    today = date.today()
    try:
        plan = config.load_plan()
    except config.ConfigError as e:
        st.error(str(e))
        return
    if not plan.weeks:
        st.info("Copy `plan.example.toml` to `private/plan.toml` to see your plan here.")
        return
    try:
        races = config.load_races()
    except config.ConfigError as e:
        st.error(str(e))  # The plan works without them.
        races = Races()
    race_days = {race.day for race in races.race}
    training, synced = data.training(today), data.last_sync()
    synced_on = synced.finished_at.date() if synced else date.min

    current = plan.weeks[plan.position(today)]
    if current.start <= today <= current.end and (planned := plan.sessions(current)):
        result = training.week(current).sessions(planned, race_days)
        show_today(result, races.on(today), today, synced_on, training.run_limit_km())

    chosen = pick_week(plan, today)
    week = plan.weeks[chosen]
    show_week(training, week, today)
    if planned := plan.sessions(week):
        result = training.week(week).sessions(planned, race_days)
        show_sessions(result, today, synced_on)
        show_export(planned, week.start)
    show_coming_up(plan.weeks[chosen + 1 : chosen + 4])
    if plan.rules:
        with st.expander("Your rules for adjusting"):
            st.markdown("\n".join(f"- {rule}" for rule in plan.rules))


if __name__ == "__main__":
    main()
