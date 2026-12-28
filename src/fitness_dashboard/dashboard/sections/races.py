"""Each race's countdown, beside what it asks for and the recent training for it."""

from datetime import date
from typing import Literal

import pandas as pd
import streamlit as st

from fitness_dashboard.dashboard.charts.common import show
from fitness_dashboard.dashboard.charts.long_run import long_run_chart
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.metrics import RacePreparation, SeasonProgress
from fitness_dashboard.metrics.race import WEEKS
from fitness_dashboard.models.frames import LongRuns
from fitness_dashboard.models.races import Race


def show_races(
    races: list[Race],
    preparation: RacePreparation,
    season: SeasonProgress | None,
    today: date,
    theme: Theme,
) -> None:
    """`season` is None without a plan."""
    if not races:
        st.info("Copy `races.example.toml` to `private/races.toml` to see your races here.")
        return
    st.caption(f"Longest means the longest session of the last {WEEKS} weeks.")
    for race in races:
        with st.container(border=True):
            countdown, training = st.columns([1, 2])
            with countdown:
                st.metric(race.name, race.countdown(today))
                st.caption(race.notes)
            with training:
                _training(race, preparation)
            if season and race.kind == "half marathon":
                _long_runs(race, season, theme)


def _training(race: Race, preparation: RacePreparation) -> None:
    if not race.distances:
        st.caption("Set this race's `kind` in `private/races.toml` to see its training.")
        return
    _parts(race, preparation)
    if race.kind == "triathlon":
        st.caption(
            f"Runs straight after a ride, last {WEEKS} weeks: {preparation.runs_off_the_bike()}"
        )
    if race.kind == "half marathon":
        _fastest(preparation, 10)
    if race.kind == "hyrox":
        _fastest(preparation, 1)
        st.caption(
            f"Classes, last {WEEKS} weeks: {preparation.classes()}, counting every activity "
            "saved as HIIT or indoor cardio. There is no data on the stations."
        )


def _fastest(preparation: RacePreparation, km: Literal[1, 10]) -> None:
    fastest = preparation.fastest_run(km)
    label = f"Fastest {km} km from Garmin, last {WEEKS} weeks"
    if fastest is None:
        st.caption(f"{label}: none recorded")
        return
    average = "" if km == 1 else f", {_pace('Run', km, fastest.seconds)}"
    st.caption(
        f"{label}: {_time(fastest.seconds)}{average}, on {fastest.day:%b} {fastest.day.day}. "
        "It can be part of an easy run, so it is not a test of your fitness."
    )


def _long_runs(race: Race, season: SeasonProgress, theme: Theme) -> None:
    weeks = season.long_runs(race.day)
    if weeks.empty:
        return
    show(long_run_chart(weeks, race.distances["Run"], theme), theme, 220)
    before = weeks[weeks[LongRuns.week] + pd.Timedelta(days=6) < pd.Timestamp(race.day)]
    if len(before):
        longest = before.loc[before[LongRuns.planned_km].idxmax()]
        week = longest["week"]
        st.caption(
            f"The longest run planned before the race week is {longest['planned_km']:g} km, "
            f"in the week of {week:%b} {week.day}."
        )


def _parts(race: Race, preparation: RacePreparation) -> None:
    parts = preparation.parts(race.distances)
    rows = []
    for sport, race_km, longest_km, seconds, day, last_day in zip(
        parts["sport"],
        parts["race_km"],
        parts["longest_km"],
        parts["duration_s"],
        parts["day"],
        parts["last_day"],
        strict=True,
    ):
        eight_runs = race.kind == "hyrox" and sport == "Run" and race_km == 8
        rows.append(
            {
                "Sport": sport,
                "Race": "8 × 1 km" if eight_runs else f"{race_km:g} km",
                "Longest": _nothing(last_day, preparation.since)
                if pd.isna(longest_km)
                else f"{_km(sport, longest_km)}, {day:%b} {day.day}",
                # Rounded down, so that 100% is the whole distance.
                "Share of distance": None
                if pd.isna(longest_km)
                else min(int(100 * longest_km / race_km), 100),
                "Average pace": _pace(sport, longest_km, seconds),
            }
        )
    bar = st.column_config.ProgressColumn(min_value=0, max_value=100, format="%d%%", color="blue")
    st.dataframe(pd.DataFrame(rows), hide_index=True, column_config={"Share of distance": bar})


def _nothing(last_day: pd.Timestamp, since: date) -> str:
    if pd.isna(last_day):
        return "Never recorded"
    if last_day >= pd.Timestamp(since):
        return "No distance recorded"
    return f"None. Last on {last_day:%b} {last_day.day}, {last_day.year}"


def _km(sport: str, km: float) -> str:
    return f"{km:.2f} km" if sport == "Swim" else f"{km:.1f} km"


def _pace(sport: str, km: float, seconds: float) -> str:
    """In the unit that the sport uses. Empty without a distance and a time."""
    if pd.isna(km) or pd.isna(seconds) or seconds <= 0:
        return ""
    if sport == "Bike":
        return f"{km / (seconds / 3600):.1f} km/h"
    per, unit = (10, "100 m") if sport == "Swim" else (1, "km")
    return f"{_time(seconds / km / per)} /{unit}"


def _time(seconds: float) -> str:
    minutes, rest = divmod(round(seconds), 60)
    return f"{minutes}:{rest:02d}"
