"""Planned and done hours for every week of the season, with its phases and races."""

from collections.abc import Sequence

import altair as alt
import pandas as pd

from fitness_dashboard.dashboard.charts.common import AnyChart
from fitness_dashboard.dashboard.theme import Theme
from fitness_dashboard.models.frames import Frame, SeasonWeeks
from fitness_dashboard.models.races import Race

PLANNED, DONE = "Planned", "Done of the plan"
ROW = 0.09  # The height of a line of labels above the bars, as a share of the highest bar.


def season_chart(weeks: Frame[SeasonWeeks], races: Sequence[Race], theme: Theme) -> AnyChart:
    first = weeks[SeasonWeeks.week].min()
    last = weeks[SeasonWeeks.week].max() + pd.Timedelta(days=7)
    inside = [race for race in races if first <= pd.Timestamp(race.day) < last]
    highest = max(float(weeks[SeasonWeeks.planned].max()), 1.0)
    x = alt.X("left:T", title=None, axis=alt.Axis(grid=False, format="%b", tickCount="month"))
    # Only as high as the bars, so that no grid line runs through a race's name.
    step = next((s for s in (0.25, 0.5, 1, 2, 5, 10) if highest / s <= 6), 50)
    ticks = [step * n for n in range(int(highest / step) + 1)]
    y = alt.Y("hours:Q", title="Hours", axis=alt.Axis(values=ticks))
    return alt.layer(
        *_races(inside, first + (last - first) / 3, highest, theme),
        _bars(weeks, theme).encode(
            x=x.scale(domain=[first.isoformat(), last.isoformat()]),
            y=y.scale(domain=[0, highest * (1 + ROW * (len(inside) + 2))]),
        ),
        *_this_week(weeks, highest, theme),
        _phases(weeks, theme),
        _pointer(weeks, highest),
    )


def _bars(weeks: Frame[SeasonWeeks], theme: Theme) -> alt.Chart:
    """The done hours in front of the planned ones, never stacked on them."""
    data = pd.concat(
        [
            weeks.assign(measure=PLANNED, hours=weeks[SeasonWeeks.planned]),
            weeks.assign(measure=DONE, hours=weeks[SeasonWeeks.done]),
        ]
    )
    data = data[data["hours"] > 0]
    left, right = _edges(data[SeasonWeeks.week])
    return (
        alt.Chart(data.assign(left=left, right=right))
        .mark_rect()
        .encode(
            x2="right:T",
            y2=alt.datum(0),
            color=alt.Color("measure:N").scale(
                domain=[DONE, PLANNED], range=[theme.sports[0], theme.planned]
            ),
        )
    )


def _pointer(weeks: Frame[SeasonWeeks], highest: float) -> alt.Chart:
    """Shows a week's values. As high as the chart, so a week without hours has them too."""
    left, right = _edges(weeks[SeasonWeeks.week])
    done = [
        status if pd.isna(hours) else f"{hours:.2f} ({status.lower()})"
        for hours, status in zip(weeks[SeasonWeeks.done], weeks[SeasonWeeks.status], strict=True)
    ]
    return (
        alt.Chart(weeks.assign(left=left, right=right, bottom=0, top=highest, result=done))
        .mark_rect(opacity=0)
        .encode(
            x="left:T",
            x2="right:T",
            y="bottom:Q",
            y2="top:Q",
            tooltip=[
                alt.Tooltip("week:T", title="Week of", format="%b %d, %Y"),
                alt.Tooltip("phase:N", title="Phase"),
                alt.Tooltip("planned:Q", title="Planned hours", format=".2f"),
                alt.Tooltip("result:N", title="Done of the plan"),
                alt.Tooltip("note:N", title="Note"),
            ],
        )
    )


def _races(
    races: Sequence[Race], early: pd.Timestamp, highest: float, theme: Theme
) -> list[alt.Chart]:
    """Each name has a line of its own, so that the names of nearby races cannot overlap."""
    layers = []
    for row, race in enumerate(sorted(races, key=lambda race: race.day), start=2):
        day = pd.Timestamp(race.day) + pd.Timedelta(hours=12)
        name = f"{race.name}, estimated date" if race.estimated else race.name
        height = highest * (1 + ROW * row)
        chart = alt.Chart(pd.DataFrame({"day": [day], "hours": [height], "race": [name]}))
        right = day < early  # Beside the line, where there is room.
        layers += [
            chart.mark_rule(color=theme.muted, opacity=0.5).encode(
                x="day:T", y="hours:Q", y2=alt.datum(0)
            ),
            chart.mark_text(
                color=theme.muted, align="left" if right else "right", dx=6 if right else -6
            ).encode(x="day:T", y="hours:Q", text="race:N"),
        ]
    return layers


def _this_week(weeks: Frame[SeasonWeeks], highest: float, theme: Theme) -> list[alt.Chart]:
    current = weeks[weeks[SeasonWeeks.current]]
    middle = current[SeasonWeeks.week] + pd.Timedelta(days=3.5)
    chart = alt.Chart(current.assign(middle=middle, hours=highest * (1 + ROW / 2)))
    x, y = alt.X("middle:T"), alt.Y("hours:Q")
    return [
        chart.mark_rule(color=theme.muted, strokeDash=[6, 4], strokeWidth=1.5).encode(
            x=x, y=y, y2=alt.datum(0)
        ),
        chart.mark_text(color=theme.muted, dy=-7, text="This week").encode(x=x, y=y),
    ]


def _phases(weeks: Frame[SeasonWeeks], theme: Theme) -> alt.Chart:
    """Each phase's name, below its first week."""
    phase = weeks[SeasonWeeks.phase]
    starts = weeks[phase != phase.shift()].assign(hours=0)
    return (
        alt.Chart(starts)
        .mark_text(color=theme.muted, align="left", baseline="top", dy=26)
        .encode(x="week:T", y="hours:Q", text="phase:N")
    )


def _edges(weeks: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Most of each week, so that its bar cannot touch the next one."""
    return weeks + pd.Timedelta(hours=8), weeks + pd.Timedelta(days=6, hours=16)
