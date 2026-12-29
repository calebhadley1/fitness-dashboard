"""What the charts share: their look, and the values shown at the pointer."""

import altair as alt
import pandas as pd
import streamlit as st

from fitness_dashboard import units
from fitness_dashboard.analysis.frames import Recovery, RollingLoad
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.store.frames import Frame

# Vega expressions for the labels of an axis in hours or km. The words match `units`, but shorter.
HOUR_LABELS = (
    "(datum.value && datum.value < 1 ? '' : floor(datum.value) + ' h ')"
    " + (datum.value % 1 ? round(datum.value % 1 * 60) + ' min' : '')"
)
KM_LABELS = f"datum.value + ' km (' + format(datum.value / {units.KM_PER_MILE}, '.1~f') + ' mi)'"

type AnyChart = alt.Chart | alt.LayerChart | alt.FacetChart


def show(chart: AnyChart, theme: Theme, height: int) -> None:
    styled = (
        chart.properties(height=height, background="transparent")
        .configure_view(stroke=None)
        .configure_axis(
            gridColor=theme.grid,
            domainColor=theme.grid,
            tickColor=theme.grid,
            labelColor=theme.muted,
            titleColor=theme.muted,
            titleFontWeight="normal",
        )
        .configure_legend(labelColor=theme.muted, orient="top", title=None, symbolType="square")
    )
    st.altair_chart(styled, theme=None)


def hover(
    data: Frame[Recovery] | Frame[RollingLoad],
    columns: dict[str, str],
    theme: Theme,
    fmt: str,
    time: str | None = None,
) -> alt.Chart:
    """A vertical line that follows the pointer and shows that day's values.

    `columns` holds each value's column and what to call it. `time` names one in hours.
    """
    near = alt.selection_point(nearest=True, on="pointerover", fields=["day"], empty=False)
    written = data.assign(time=data[time].map(units.hours, na_action="ignore")) if time else data
    tooltips = [
        alt.Tooltip("time:N", title=name)
        if column == time
        else alt.Tooltip(f"{column}:Q", title=name, format=fmt)
        for column, name in columns.items()
    ]
    return (
        alt.Chart(written)
        .mark_rule(color=theme.muted)
        .encode(
            x="day:T",
            opacity=alt.condition(near, alt.value(0.6), alt.value(0)),
            tooltip=[alt.Tooltip("day:T", title="Day", format="%b %d, %Y"), *tooltips],
        )
        .add_params(near)
    )


def week_edges(weeks: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Most of each week, so that its bar cannot touch the next one."""
    return weeks + pd.Timedelta(hours=8), weeks + pd.Timedelta(days=6, hours=16)
