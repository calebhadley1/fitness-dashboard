"""The plan for a week, beside what was done."""

from datetime import date

import streamlit as st

from fitness_dashboard import config, metrics
from fitness_dashboard.dashboard import data
from fitness_dashboard.dashboard.sections.coming_up import show_coming_up
from fitness_dashboard.dashboard.sections.sessions import show_sessions, show_today
from fitness_dashboard.dashboard.sections.week_picker import pick_week
from fitness_dashboard.dashboard.sections.week_progress import show_week


def main() -> None:
    today = date.today()
    try:
        plan, races = config.load_plan(), config.load_races()
    except config.ConfigError as e:
        st.error(str(e))
        return
    if not plan.weeks:
        st.info("Copy `plan.example.toml` to `private/plan.toml` to see your plan here.")
        return
    activities = data.activities()

    current = plan.weeks[plan.position(today)]
    if current.start <= today <= current.end and (planned := plan.sessions(current)):
        result = metrics.session_results(activities, current, planned)
        show_today(result, races.on(today), today)

    chosen = pick_week(plan, today)
    week = plan.weeks[chosen]
    show_week(activities, week, today)
    if planned := plan.sessions(week):
        show_sessions(metrics.session_results(activities, week, planned), today)
    show_coming_up(plan.weeks[chosen + 1 : chosen + 4])
    if plan.rules:
        with st.expander("Your rules for adjusting"):
            st.markdown("\n".join(f"- {rule}" for rule in plan.rules))


if __name__ == "__main__":
    main()
