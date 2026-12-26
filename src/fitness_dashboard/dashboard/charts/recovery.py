"""One daily health value over time."""

import altair as alt
import pandas as pd

from fitness_dashboard.dashboard.charts.common import AnyChart, hover
from fitness_dashboard.dashboard.theme import Theme


def recovery_chart(
    daily: pd.DataFrame, column: str, axis_title: str, label: str, theme: Theme, band: bool = False
) -> AnyChart:
    """`band` shades the usual HRV range behind the line."""
    x = alt.X("day:T", title=None, axis=alt.Axis(grid=False, format="%b %d", tickCount=5))
    y = alt.Y(f"{column}:Q", title=axis_title, axis=alt.Axis(tickCount=4)).scale(zero=False)
    base = alt.Chart(daily)
    blue = theme.sports[0]
    # The dots keep a day visible when the days around it have no value.
    dots = alt.OverlayMarkDef(size=14, color=blue)
    line = base.mark_line(strokeWidth=2, color=blue, point=dots).encode(x=x, y=y)
    layers = []
    columns = {column: label}
    if band:
        layers.append(
            base.mark_area(color=theme.muted, opacity=0.15).encode(
                x=x, y=alt.Y("hrv_low:Q", title=axis_title).scale(zero=False), y2="hrv_high:Q"
            )
        )
        columns |= {"hrv_low": "Usual low", "hrv_high": "Usual high"}
    return alt.layer(*layers, line, hover(daily, columns, theme, ".1f"))
