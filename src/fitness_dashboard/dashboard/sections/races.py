"""Race countdowns."""

from datetime import date

import streamlit as st

from fitness_dashboard import config


def show_races(today: date) -> None:
    try:
        races = config.load_races().upcoming(today)
    except config.ConfigError as e:
        st.error(str(e))
        return
    if not races:
        st.info("Copy `races.example.toml` to `private/races.toml` to see race countdowns here.")
        return
    for tile, race in zip(st.columns(max(len(races), 3)), races, strict=False):
        tile.metric(race.name, race.countdown(today), border=True)
        tile.caption(race.notes)
