"""The longest run of each week up to a race, planned and done."""

import altair as alt
import pandas as pd

from fitness_dashboard import units
from fitness_dashboard.analysis.frames import LongRuns
from fitness_dashboard.dashboard.charts.common import KM_LABELS, AnyChart, week_edges
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.store.frames import Frame

PLANNED, DONE = "Planned", "Done"


def long_run_chart(weeks: Frame[LongRuns], race_km: float, theme: Theme) -> AnyChart:
    first = weeks[LongRuns.week].min()
    last = weeks[LongRuns.week].max() + pd.Timedelta(days=7)
    highest = max(race_km, weeks[[LongRuns.planned_km, LongRuns.done_km]].max().max())
    left, right = week_edges(weeks[LongRuns.week])
    done = [
        _result(km, status)
        for km, status in zip(weeks[LongRuns.done_km], weeks[LongRuns.status], strict=True)
    ]
    data = weeks.assign(
        left=left,
        right=right,
        # Narrower than the planned bar, which stays visible beside a longer run.
        done_left=left + pd.Timedelta(days=1.5),
        done_right=right - pd.Timedelta(days=1.5),
        bottom=0,
        top=highest,
        result=done,
        plan=weeks[LongRuns.planned_km].map(units.distance),
    )
    x = alt.X("left:T", title=None, axis=alt.Axis(grid=False, format="%b", tickCount="month"))
    x = x.scale(domain=[first.isoformat(), last.isoformat()])
    y = alt.Y("planned_km:Q", title="Longest run", axis=alt.Axis(tickCount=4, labelExpr=KM_LABELS))
    y = y.scale(domain=[0, highest * 1.15])  # Room for the race's label.
    color = alt.Color("measure:N").scale(
        domain=[DONE, PLANNED], range=[theme.sports[0], theme.planned]
    )
    base = alt.Chart(data)
    planned = (
        base.transform_calculate(measure=f"'{PLANNED}'")
        .mark_rect()
        .encode(x=x, x2="right:T", y=y, y2=alt.datum(0), color=color)
    )
    ran = (
        base.transform_filter("isValid(datum.done_km)")
        .transform_calculate(measure=f"'{DONE}'")
        .mark_rect()
        .encode(x="done_left:T", x2="done_right:T", y="done_km:Q", y2=alt.datum(0), color=color)
    )
    race = alt.Chart(pd.DataFrame({"km": [race_km], "at": [first]}))
    line = race.mark_rule(color=theme.muted, strokeDash=[6, 4], strokeWidth=1.5).encode(y="km:Q")
    label = race.mark_text(
        color=theme.muted, align="left", dx=4, dy=-8, text=f"Race, {units.distance(race_km)}"
    ).encode(x="at:T", y="km:Q")
    # Invisible and as high as the chart, so that every week can be pointed at.
    pointer = base.mark_rect(opacity=0).encode(
        x="left:T",
        x2="right:T",
        y="bottom:Q",
        y2="top:Q",
        tooltip=[
            alt.Tooltip("week:T", title="Week of", format="%b %d, %Y"),
            alt.Tooltip("plan:N", title="Planned"),
            alt.Tooltip("result:N", title="Longest run"),
        ],
    )
    return alt.layer(planned, ran, line, label, pointer)


def _result(km: float, status: str) -> str:
    if status == "Over":  # Beside the planned distance, the word would read as "too far".
        return "None" if pd.isna(km) else units.distance(km)
    return status if pd.isna(km) else f"{units.distance(km)}, {status.lower()}"
