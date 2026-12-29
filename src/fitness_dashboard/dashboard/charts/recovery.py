"""One daily health value over time."""

import altair as alt

from fitness_dashboard.analysis.frames import Recovery
from fitness_dashboard.dashboard.charts.common import HOUR_LABELS, AnyChart, hover
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.store.frames import Frame


def recovery_chart(
    daily: Frame[Recovery],
    column: str,
    axis_title: str,
    label: str,
    theme: Theme,
    band: bool = False,
) -> AnyChart:
    """`band` shades the usual HRV range behind the line."""
    x = alt.X("day:T", title=None, axis=alt.Axis(grid=False, format="%b %d", tickCount=5))
    time = column == Recovery.sleep_h
    axis = alt.Axis(tickCount=4, labelExpr=HOUR_LABELS) if time else alt.Axis(tickCount=4)
    y = alt.Y(f"{column}:Q", title=axis_title, axis=axis).scale(zero=False)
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
                x=x,
                y=alt.Y(f"{Recovery.hrv_low}:Q", title=axis_title).scale(zero=False),
                y2=f"{Recovery.hrv_high}:Q",
            )
        )
        columns |= {Recovery.hrv_low: "Usual low", Recovery.hrv_high: "Usual high"}
    return alt.layer(
        *layers, line, hover(daily, columns, theme, ".1f", time=column if time else None)
    )
