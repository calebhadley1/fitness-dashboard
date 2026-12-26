"""Training load over time."""

import altair as alt
import pandas as pd

from fitness_dashboard.dashboard.charts.common import AnyChart, hover
from fitness_dashboard.dashboard.theme import Theme


def load_chart(load: pd.DataFrame, theme: Theme) -> AnyChart:
    names = ["Last 7 days", "4-week average"]
    long = load.melt("day", names, var_name="measure", value_name="load")
    lines = (
        alt.Chart(long)
        .mark_line(strokeWidth=2, strokeCap="round", strokeJoin="round")
        .encode(
            x=alt.X("day:T", title=None, axis=alt.Axis(grid=False, format="%b %d")),
            y=alt.Y("load:Q", title="Training load", axis=alt.Axis(tickCount=5)),
            color=alt.Color("measure:N", legend=alt.Legend(symbolType="stroke")).scale(
                domain=names, range=theme.sports[:2]
            ),
        )
    )
    return lines + hover(load, {name: name for name in names}, theme, ".0f")
