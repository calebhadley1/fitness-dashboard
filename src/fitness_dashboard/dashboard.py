"""The overview page. Open it with `fitness-dashboard show`."""

from datetime import date, datetime, timedelta

import altair as alt
import pandas as pd
import streamlit as st

from fitness_dashboard import config, metrics
from fitness_dashboard.sports import SPORTS
from fitness_dashboard.storage import Storage

STALE_AFTER = timedelta(hours=36)
RANGES = {"3 months": 13, "6 months": 26, "1 year": 52}

# A colorblind-checked palette. The order is part of the check, so sports keep their color.
LIGHT = {
    "sports": ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac"],
    "surface": "#ffffff",
    "ink": "#191919",
    "muted": "#666666",
    "grid": "#e7e7e7",
}
DARK = {
    "sports": ["#338ced", "#e76624", "#00a888", "#d28e05", "#e24d8b"],
    "surface": "#191919",
    "ink": "#efefef",
    "muted": "#9c9c9c",
    "grid": "#303030",
}


def show(chart: alt.Chart | alt.LayerChart | alt.FacetChart, theme: dict, height: int) -> None:
    styled = (
        chart.properties(height=height, background="transparent")
        .configure_view(stroke=None)
        .configure_axis(
            gridColor=theme["grid"],
            domainColor=theme["grid"],
            tickColor=theme["grid"],
            labelColor=theme["muted"],
            titleColor=theme["muted"],
            titleFontWeight="normal",
        )
        .configure_legend(labelColor=theme["muted"], orient="top", title=None, symbolType="square")
    )
    st.altair_chart(styled, theme=None)


def hours_chart(hours: pd.DataFrame, theme: dict) -> alt.Chart:
    starts = sorted(hours["week"].unique())
    weeks = len(starts)
    # Label real week starts, counting back from this week. The default ticks fall on Sundays.
    ticks = [
        alt.DateTime(year=w.year, month=w.month, date=w.day)
        for w in starts[::-1][:: max(1, weeks // 6)]
    ]
    data = hours[hours["hours"] > 0].copy()
    # Every edge is set here. Bars span most of their own week, so they cannot overlap however
    # narrow the chart is, and Altair does not stack bars whose sides are set.
    half = pd.Timedelta(days=2.9)
    data["left"], data["right"] = data["week"] - half, data["week"] + half
    data = data.sort_values("sport", key=lambda sports: sports.map(SPORTS.index))
    data["top"] = data.groupby("week")["hours"].cumsum()
    data["bottom"] = data["top"] - data["hours"]
    return (
        alt.Chart(data)
        .mark_rect(stroke=theme["surface"], strokeWidth=1)
        .encode(
            x=alt.X(
                "left:T",
                title="Week starting",
                axis=alt.Axis(grid=False, format="%b %d", values=ticks),
            ).scale(
                domain=[
                    (hours["week"].min() - pd.Timedelta(days=4)).isoformat(),
                    (hours["week"].max() + pd.Timedelta(days=4)).isoformat(),
                ]
            ),
            x2="right:T",
            y=alt.Y("top:Q", title="Hours", axis=alt.Axis(tickCount=5)),
            y2="bottom:Q",
            color=alt.Color("sport:N").scale(domain=SPORTS, range=theme["sports"]),
            tooltip=[
                alt.Tooltip("week:T", title="Week of", format="%b %d, %Y"),
                alt.Tooltip("sport:N", title="Sport"),
                alt.Tooltip("hours:Q", title="Hours", format=".1f"),
            ],
        )
    )


def load_chart(load: pd.DataFrame, theme: dict) -> alt.LayerChart | alt.FacetChart:
    names = ["Last 7 days", "4-week average"]
    long = load.melt("day", names, var_name="measure", value_name="load")
    lines = (
        alt.Chart(long)
        .mark_line(strokeWidth=2, strokeCap="round", strokeJoin="round")
        .encode(
            x=alt.X("day:T", title=None, axis=alt.Axis(grid=False, format="%b %d")),
            y=alt.Y("load:Q", title="Training load", axis=alt.Axis(tickCount=5)),
            color=alt.Color("measure:N", legend=alt.Legend(symbolType="stroke")).scale(
                domain=names, range=theme["sports"][:2]
            ),
        )
    )
    return lines + hover(load, names, theme, ".0f")


def recovery_chart(
    daily: pd.DataFrame, column: str, title: str, theme: dict, band: bool = False
) -> alt.LayerChart | alt.FacetChart:
    x = alt.X("day:T", title=None, axis=alt.Axis(grid=False, format="%b %d", tickCount=5))
    y = alt.Y(f"{column}:Q", title=title, axis=alt.Axis(tickCount=4)).scale(zero=False)
    base = alt.Chart(daily)
    blue = theme["sports"][0]
    # The dots keep a day visible when the days around it have no value.
    dots = alt.OverlayMarkDef(size=14, color=blue)
    line = base.mark_line(strokeWidth=2, color=blue, point=dots).encode(x=x, y=y)
    layers = []
    columns = [column]
    if band:
        layers.append(
            base.mark_area(color=theme["muted"], opacity=0.15).encode(
                x=x, y=alt.Y("hrv_low:Q", title=title).scale(zero=False), y2="hrv_high:Q"
            )
        )
        columns += ["hrv_low", "hrv_high"]
    return alt.layer(*layers, line, hover(daily, columns, theme, ".1f"))


def hover(data: pd.DataFrame, columns: list[str], theme: dict, fmt: str) -> alt.Chart:
    """A vertical line that follows the pointer and shows that day's values."""
    near = alt.selection_point(nearest=True, on="pointerover", fields=["day"], empty=False)
    labels = {"hrv_low": "Usual low", "hrv_high": "Usual high", "hrv": "HRV (ms)"}
    labels |= {"resting_hr": "Resting HR", "sleep_h": "Sleep (h)"}
    return (
        alt.Chart(data)
        .mark_rule(color=theme["muted"])
        .encode(
            x="day:T",
            opacity=alt.condition(near, alt.value(0.6), alt.value(0)),
            tooltip=[alt.Tooltip("day:T", title="Day", format="%b %d, %Y")]
            + [alt.Tooltip(f"{c}:Q", title=labels.get(c, c), format=fmt) for c in columns],
        )
        .add_params(near)
    )


def race_tiles(today: date) -> None:
    try:
        races = [r for r in config.load_races() if r.day >= today]
    except config.ConfigError as e:
        st.error(str(e))
        return
    if not races:
        st.info("Copy `races.example.toml` to `private/races.toml` to see race countdowns here.")
        return
    for tile, race in zip(st.columns(max(len(races), 3)), races, strict=False):
        weeks, days = divmod((race.day - today).days, 7)
        countdown = f"About {weeks} wk" if race.estimated else f"{weeks} wk {days} d"
        tile.metric(race.name, countdown, border=True)
        notes = [f"{race.day:%b %d, %Y}"]
        if race.estimated:
            notes.append("estimated date")
        if race.target:
            notes.append(f"target {race.target}")
        tile.caption(" · ".join(notes))


def recovery_tiles(daily: pd.DataFrame, today: date) -> None:
    tiles = [
        ("HRV", "hrv", "ms", 0, "normal"),
        ("Resting heart rate", "resting_hr", "bpm", 0, "inverse"),
        ("Sleep", "sleep_h", "h", 1, "normal"),
    ]
    for tile, (label, column, unit, digits, color) in zip(st.columns(3), tiles, strict=True):
        week = metrics.recent_average(daily, column, today, 7)
        month = metrics.recent_average(daily, column, today, 28)
        change = None if week is None or month is None else round(week - month, digits)
        tile.metric(
            f"{label}, 7-day average",
            "Not enough data" if week is None else f"{week:.{digits}f} {unit}",
            # Zero would otherwise show as an improvement, or as "-0".
            f"{change:+.{digits}f} {unit} vs 28-day" if change else None,
            delta_color=color,  # pyright: ignore[reportArgumentType]
            border=True,
        )


def balance_table(rows: pd.DataFrame) -> None:
    def since(days: float | None) -> str:
        if pd.isna(days):
            return "Never recorded"
        return {0: "Today", 1: "Yesterday"}.get(int(days), f"{int(days)} days ago")

    table = pd.DataFrame(
        {
            "Sport": rows["sport"],
            "Last 7 days": rows["last_7"].map("{:.1f} h".format),
            "Weekly average, 4 weeks": rows["weekly_avg"].map("{:.1f} h".format),
            "Last session": rows["days_since"].map(since),
        }
    )
    st.dataframe(table, hide_index=True)


def main() -> None:
    st.set_page_config(page_title="Fitness dashboard", layout="wide")
    today = date.today()
    theme = DARK if st.context.theme.type == "dark" else LIGHT
    with Storage(config.DB_PATH) as storage:
        activities, daily, synced = storage.activities(), storage.daily(), storage.last_sync()
    activities = metrics.count_races_once(activities)
    daily["sleep_h"] = daily["sleep_s"] / 3600

    st.title("Training overview")
    if synced is None:
        st.warning("No finished sync yet. Run `fitness-dashboard sync`, then reload.")
        return
    st.caption(f"Synced {synced.finished_at:%b %d, %Y at %H:%M}")
    if synced.skipped:
        st.warning(f"The last sync skipped {synced.skipped} records it could not read.")
    if datetime.now() - synced.finished_at > STALE_AFTER:
        st.warning("This data is more than a day old. Run `fitness-dashboard sync` to refresh it.")

    race_tiles(today)

    st.subheader("Balance across sports")
    balance_table(metrics.balance(activities, today))

    chosen = st.segmented_control("Show", list(RANGES), default="3 months", required=True)
    weeks = RANGES[chosen]
    hours = metrics.weekly_hours(activities, today, weeks)
    load = metrics.rolling_load(activities, today, weeks * 7)

    left, right = st.columns(2)
    with left:
        st.subheader("Weekly hours")
        st.caption("The last bar is this week so far.")
        show(hours_chart(hours, theme), theme, 300)
    with right:
        st.subheader("Training load")
        st.caption(
            "Added up here from Garmin's load for each activity: the last 7 days, "
            "and the weekly average of the last 28."
        )
        show(load_chart(load, theme), theme, 300)

    st.subheader("Recovery")
    recovery_tiles(daily, today)
    shown = daily[daily["day"] > pd.Timestamp(today - timedelta(weeks * 7))]
    # Days without a value stay as gaps in the line.
    shown = shown.set_index("day").asfreq("D").reset_index() if len(shown) else shown
    charts = [
        ("hrv", "HRV (ms)", "Shaded: your usual range, from Garmin."),
        ("resting_hr", "Beats per minute", "Resting heart rate."),
        ("sleep_h", "Hours", "Sleep per night."),
    ]
    for column, (name, title, note) in zip(st.columns(3), charts, strict=True):
        with column:
            st.caption(note)
            show(recovery_chart(shown, name, title, theme, band=name == "hrv"), theme, 200)

    with st.expander("See the numbers"):
        table = hours.pivot(index="week", columns="sport", values="hours")[SPORTS]
        table.index = pd.DatetimeIndex(table.index).strftime("%Y-%m-%d")
        st.caption("Hours per week")
        st.dataframe(table.iloc[::-1].round(1))
        st.caption("Load and recovery per day")
        days = load.merge(shown[["day", "hrv", "resting_hr", "sleep_h"]], on="day", how="left")
        days["day"] = days["day"].dt.strftime("%Y-%m-%d")
        st.dataframe(days.iloc[::-1].round(1), hide_index=True)


if __name__ == "__main__":
    main()
