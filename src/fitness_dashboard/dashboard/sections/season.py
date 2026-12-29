"""The whole season: planned and done hours per week."""

from collections.abc import Sequence
from datetime import date

import pandas as pd
import streamlit as st

from fitness_dashboard import units
from fitness_dashboard.analysis import SeasonProgress
from fitness_dashboard.analysis.frames import SeasonWeeks
from fitness_dashboard.dashboard.charts.common import show
from fitness_dashboard.dashboard.charts.season import season_chart
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.planning.races import Race
from fitness_dashboard.planning.sessions import PARTS
from fitness_dashboard.store.frames import Frame


def show_season(
    season: SeasonProgress, races: Sequence[Race], synced_on: date, theme: Theme
) -> None:
    st.subheader("Season")
    chosen = st.segmented_control("Show", ["All", *PARTS], default="All", required=True)
    weeks = season.weeks(next((part for part in PARTS if part == chosen), None))
    show(season_chart(weeks, races, theme), theme, 340)
    st.caption(
        "Only planned hours count as done. Extra time in one sport does not make up for another."
    )
    if weeks[SeasonWeeks.status].isin(["Not synced yet", "Partly synced"]).any():
        st.caption(
            f"Your last sync was on {synced_on:%b} {synced_on.day}, "
            "so hours are missing for the weeks since then."
        )
    _numbers(weeks)


def _numbers(weeks: Frame[SeasonWeeks]) -> None:
    done = weeks[SeasonWeeks.done]
    table = pd.DataFrame(
        {
            "Week of": weeks[SeasonWeeks.week].dt.strftime("%Y-%m-%d"),
            "Phase": weeks[SeasonWeeks.phase],
            "Planned": weeks[SeasonWeeks.planned].map(units.hours),
            "Done": ["" if pd.isna(hours) else units.hours(hours) for hours in done],
            "Status": weeks[SeasonWeeks.status],
            "Note": weeks[SeasonWeeks.note],
        }
    )
    with st.expander("See the numbers"):
        st.dataframe(table, hide_index=True)
