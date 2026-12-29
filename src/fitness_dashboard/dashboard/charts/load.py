"""Training load over time."""

import altair as alt

from fitness_dashboard.analysis.frames import RollingLoad
from fitness_dashboard.dashboard.charts.common import AnyChart, hover
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.store.frames import Frame


def load_chart(load: Frame[RollingLoad], theme: Theme) -> AnyChart:
    names = [RollingLoad.last_7_days, RollingLoad.four_week_average]
    long = load.melt(RollingLoad.day, names, var_name="measure", value_name="load")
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
