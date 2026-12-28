"""What the charts share: their look, and the values shown at the pointer."""

import altair as alt
import pandas as pd
import streamlit as st

from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.models.frames import Frame, Recovery, RollingLoad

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
    data: Frame[Recovery] | Frame[RollingLoad], columns: dict[str, str], theme: Theme, fmt: str
) -> alt.Chart:
    """A vertical line that follows the pointer and shows that day's values.

    `columns` holds each value's column and what to call it.
    """
    near = alt.selection_point(nearest=True, on="pointerover", fields=["day"], empty=False)
    return (
        alt.Chart(data)
        .mark_rule(color=theme.muted)
        .encode(
            x="day:T",
            opacity=alt.condition(near, alt.value(0.6), alt.value(0)),
            tooltip=[alt.Tooltip("day:T", title="Day", format="%b %d, %Y")]
            + [alt.Tooltip(f"{c}:Q", title=name, format=fmt) for c, name in columns.items()],
        )
        .add_params(near)
    )


def week_edges(weeks: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Most of each week, so that its bar cannot touch the next one."""
    return weeks + pd.Timedelta(hours=8), weeks + pd.Timedelta(days=6, hours=16)
