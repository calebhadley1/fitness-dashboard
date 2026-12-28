"""HRV, resting heart rate and sleep: recent averages, then a chart of each."""

import streamlit as st

from fitness_dashboard.dashboard.charts.common import show
from fitness_dashboard.dashboard.charts.recovery import recovery_chart
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.metrics import RecoveryHistory
from fitness_dashboard.models.frames import Frame, Recovery


def show_recovery(recovery: RecoveryHistory, shown: Frame[Recovery], theme: Theme) -> None:
    """The averages come from `recovery`, and the charts cover the days in `shown`."""
    st.subheader("Recovery")
    _tiles(recovery)
    _charts(shown, theme)


def _tiles(recovery: RecoveryHistory) -> None:
    tiles = [
        ("HRV", Recovery.hrv, "ms", 0, "normal"),
        ("Resting heart rate", Recovery.resting_hr, "bpm", 0, "inverse"),
        ("Sleep", Recovery.sleep_h, "h", 1, "normal"),
    ]
    for tile, (label, column, unit, digits, color) in zip(st.columns(3), tiles, strict=True):
        week = recovery.average(column, 7)
        month = recovery.average(column, 28)
        change = None if week is None or month is None else round(week - month, digits)
        tile.metric(
            f"{label}, 7-day average",
            "Not enough data" if week is None else f"{week:.{digits}f} {unit}",
            # Zero would otherwise show as an improvement, or as "-0".
            f"{change:+.{digits}f} {unit} vs 28-day" if change else None,
            delta_color=color,  # pyright: ignore[reportArgumentType]
            border=True,
        )


def _charts(shown: Frame[Recovery], theme: Theme) -> None:
    charts = [
        (Recovery.hrv, "HRV (ms)", "HRV (ms)", "Shaded: your usual range, from Garmin."),
        (Recovery.resting_hr, "Beats per minute", "Resting HR", "Resting heart rate."),
        (Recovery.sleep_h, "Hours", "Sleep (h)", "Sleep per night."),
    ]
    for tile, (column, axis_title, label, note) in zip(st.columns(3), charts, strict=True):
        with tile:
            st.caption(note)
            chart = recovery_chart(
                shown, column, axis_title, label, theme, band=column == Recovery.hrv
            )
            show(chart, theme, 200)
