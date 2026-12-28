"""Each race's countdown, beside the recent training in its sports."""

from datetime import date

import streamlit as st

from fitness_dashboard.dashboard.sections.sports import show_sports
from fitness_dashboard.models.frames import Frame, SportBalance
from fitness_dashboard.models.races import Race


def show_races(races: list[Race], balance: Frame[SportBalance], today: date) -> None:
    if not races:
        st.info("Copy `races.example.toml` to `private/races.toml` to see your races here.")
    for race in races:
        with st.container(border=True):
            countdown, training = st.columns([1, 2])
            with countdown:
                st.metric(race.name, race.countdown(today))
                st.caption(race.notes)
            with training:
                if race.kind:
                    show_sports(balance[balance[SportBalance.sport].isin(race.sports)])
                else:
                    st.caption(
                        "Set this race's `kind` in `private/races.toml` to see its training."
                    )
