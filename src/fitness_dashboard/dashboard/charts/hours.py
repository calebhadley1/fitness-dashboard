"""Hours per week, stacked by sport."""

import altair as alt
import pandas as pd

from fitness_dashboard import units
from fitness_dashboard.analysis.frames import WeeklyHours
from fitness_dashboard.dashboard.charts.common import HOUR_LABELS
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.sports import SPORTS
from fitness_dashboard.store.frames import Frame


def hours_chart(hours: Frame[WeeklyHours], theme: Theme) -> alt.Chart:
    starts = sorted(hours[WeeklyHours.week].unique())
    weeks = len(starts)
    # Label real week starts, counting back from this week. The default ticks fall on Sundays.
    ticks = [
        alt.DateTime(year=w.year, month=w.month, date=w.day)
        for w in starts[::-1][:: max(1, weeks // 6)]
    ]
    data = hours[hours[WeeklyHours.hours] > 0].copy()
    # Every edge is set here. Bars span most of their own week, so they cannot overlap however
    # narrow the chart is, and Altair does not stack bars whose sides are set.
    half = pd.Timedelta(days=2.9)
    data["left"], data["right"] = data[WeeklyHours.week] - half, data[WeeklyHours.week] + half
    data = data.sort_values("sport", key=lambda sports: sports.map(SPORTS.index))
    data["time"] = data[WeeklyHours.hours].map(units.hours)
    data["top"] = data.groupby("week")["hours"].cumsum()
    data["bottom"] = data["top"] - data[WeeklyHours.hours]
    return (
        alt.Chart(data)
        .mark_rect(stroke=theme.surface, strokeWidth=1)
        .encode(
            x=alt.X(
                "left:T",
                title="Week starting",
                axis=alt.Axis(grid=False, format="%b %d", values=ticks),
            ).scale(
                domain=[
                    (hours[WeeklyHours.week].min() - pd.Timedelta(days=4)).isoformat(),
                    (hours[WeeklyHours.week].max() + pd.Timedelta(days=4)).isoformat(),
                ]
            ),
            x2="right:T",
            y=alt.Y("top:Q", title="Time", axis=alt.Axis(tickCount=5, labelExpr=HOUR_LABELS)),
            y2="bottom:Q",
            color=alt.Color("sport:N").scale(domain=SPORTS, range=theme.sports),
            tooltip=[
                alt.Tooltip("week:T", title="Week of", format="%b %d, %Y"),
                alt.Tooltip("sport:N", title="Sport"),
                alt.Tooltip("time:N", title="Time"),
            ],
        )
    )
