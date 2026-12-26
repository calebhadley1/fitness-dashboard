"""HRV, resting heart rate and sleep: recent averages, then a chart of each."""

from datetime import date

import pandas as pd
import streamlit as st

from fitness_dashboard import metrics
from fitness_dashboard.dashboard.charts.common import show
from fitness_dashboard.dashboard.charts.recovery import recovery_chart
from fitness_dashboard.dashboard.theme import Theme


def show_recovery(daily: pd.DataFrame, shown: pd.DataFrame, today: date, theme: Theme) -> None:
    """The averages come from `daily`, and the charts cover the days in `shown`."""
    st.subheader("Recovery")
    _tiles(daily, today)
    _charts(shown, theme)


def _tiles(daily: pd.DataFrame, today: date) -> None:
    tiles = [
        ("HRV", "hrv", "ms", 0, "normal"),
        ("Resting heart rate", "resting_hr", "bpm", 0, "inverse"),
        ("Sleep", "sleep_h", "h", 1, "normal"),
    ]
    for tile, (label, column, unit, digits, color) in zip(st.columns(3), tiles, strict=True):
        week = metrics.recent_average(daily, column, today, 7)
        month = metrics.recent_average(daily, column, today, 28)
        change = None if week is None or month is None else round(week - month, digits)
        tile.metric(
            f"{label}, 7-day average",
            "Not enough data" if week is None else f"{week:.{digits}f} {unit}",
            # Zero would otherwise show as an improvement, or as "-0".
            f"{change:+.{digits}f} {unit} vs 28-day" if change else None,
            delta_color=color,  # pyright: ignore[reportArgumentType]
            border=True,
        )


def _charts(shown: pd.DataFrame, theme: Theme) -> None:
    charts = [
        ("hrv", "HRV (ms)", "HRV (ms)", "Shaded: your usual range, from Garmin."),
        ("resting_hr", "Beats per minute", "Resting HR", "Resting heart rate."),
        ("sleep_h", "Hours", "Sleep (h)", "Sleep per night."),
    ]
    for tile, (column, axis_title, label, note) in zip(st.columns(3), charts, strict=True):
        with tile:
            st.caption(note)
            chart = recovery_chart(shown, column, axis_title, label, theme, band=column == "hrv")
            show(chart, theme, 200)
