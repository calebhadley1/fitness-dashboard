"""HRV, resting heart rate and sleep: recent averages, then a chart of each."""

import streamlit as st

from fitness_dashboard import units
from fitness_dashboard.analysis import RecoveryHistory
from fitness_dashboard.analysis.frames import Recovery
from fitness_dashboard.dashboard.charts.common import show
from fitness_dashboard.dashboard.charts.recovery import recovery_chart
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.store.frames import Frame


def show_recovery(recovery: RecoveryHistory, shown: Frame[Recovery], theme: Theme) -> None:
    """The averages come from `recovery`, and the charts cover the days in `shown`."""
    st.subheader("Recovery")
    _tiles(recovery)
    _charts(shown, theme)


def _tiles(recovery: RecoveryHistory) -> None:
    tiles = [
        ("HRV", Recovery.hrv, "{:.0f} ms".format, "normal"),
        ("Resting heart rate", Recovery.resting_hr, "{:.0f} bpm".format, "inverse"),
        ("Sleep", Recovery.sleep_h, units.hours, "normal"),
    ]
    for tile, (label, column, written, color) in zip(st.columns(3), tiles, strict=True):
        week = recovery.average(column, 7)
        month = recovery.average(column, 28)
        change = 0 if week is None or month is None else week - month
        size = written(abs(change))
        tile.metric(
            f"{label}, 7-day average",
            "Not enough data" if week is None else written(week),
            # A change that rounds to zero would otherwise show as an improvement.
            f"{'-' if change < 0 else '+'}{size} vs 28-day" if size != written(0) else None,
            delta_color=color,  # pyright: ignore[reportArgumentType]
            border=True,
        )


def _charts(shown: Frame[Recovery], theme: Theme) -> None:
    charts = [
        (Recovery.hrv, "HRV (ms)", "HRV (ms)", "Shaded: your usual range, from Garmin."),
        (Recovery.resting_hr, "Beats per minute", "Resting HR", "Resting heart rate."),
        (Recovery.sleep_h, "Time asleep", "Sleep", "Sleep per night."),
    ]
    for tile, (column, axis_title, label, note) in zip(st.columns(3), charts, strict=True):
        with tile:
            st.caption(note)
            chart = recovery_chart(
                shown, column, axis_title, label, theme, band=column == Recovery.hrv
            )
            show(chart, theme, 200)
