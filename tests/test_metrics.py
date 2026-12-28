from datetime import date

import pandas as pd
import pytest

from fitness_dashboard import metrics
from fitness_dashboard.models.plan import PlannedWeek
from fitness_dashboard.sports import sport_of

TODAY = date(2030, 3, 15)  # a Friday


def frame(*rows: tuple[str, str, float, float]) -> pd.DataFrame:
    data = pd.DataFrame(rows, columns=["started_at", "sport", "duration_s", "training_load"])
    return data.assign(started_at=pd.to_datetime(data["started_at"]))


ACTIVITIES = frame(
    ("2030-03-10 23:30", "Run", 3600, 80),  # Sunday: the week before
    ("2030-03-11 06:00", "Run", 1800, 40),  # Monday: this week
    ("2030-03-15 06:00", "Strength", 3600, 60),
    ("2030-02-20 06:00", "Bike", 7200, 100),
)


def test_weekly_hours_split_on_monday_and_fill_gaps():
    hours = metrics.weekly_hours(ACTIVITIES, TODAY, 12).set_index(["week", "sport"])["hours"]
    assert len(hours) == 60
    assert hours[pd.Timestamp("2030-03-04"), "Run"] == 1
    assert hours[pd.Timestamp("2030-03-11"), "Run"] == 0.5
    assert hours[pd.Timestamp("2030-03-11"), "Swim"] == 0


def test_a_triathlon_is_counted_once_with_or_without_its_legs():
    race = frame(
        ("2030-03-15 08:00", "Other", 7200, 200),  # The whole race
        ("2030-03-15 08:00", "Swim", 1800, 50),
        ("2030-03-15 08:30", "Run", 5400, 150),
        ("2030-03-15 18:00", "Run", 600, 10),  # A separate jog that evening
    ).assign(is_parent=[True, False, False, False])
    assert metrics.count_races_once(race)["duration_s"].sum() == 7800
    assert metrics.count_races_once(race.iloc[[0, 3]])["duration_s"].sum() == 7800


def test_rolling_load_compares_the_week_with_the_month():
    last = metrics.rolling_load(ACTIVITIES, TODAY, 30).iloc[-1]
    assert last["Last 7 days"] == 180
    assert last["4-week average"] == 70


def test_balance_reports_a_sport_never_done():
    rows = metrics.balance(ACTIVITIES, TODAY).set_index("sport")
    assert rows.loc["Run", "last_7"] == 1.5
    assert rows.loc["Bike", "weekly_avg"] == 0.5
    assert rows.loc["Bike", "days_since"] == 23
    assert pd.isna(rows.loc["Swim", "days_since"])


def test_balance_leaves_out_activities_dated_in_the_future():
    # A watch with a wrong clock can date one there.
    activities = frame(("2030-03-13 06:00", "Run", 3600, 80), ("2030-03-18 06:00", "Run", 7200, 80))
    run = metrics.balance(activities, TODAY).set_index("sport").loc["Run"]
    assert (run["last_7"], run["days_since"]) == (1, 2)


def test_metrics_accept_an_empty_history():
    assert metrics.weekly_hours(frame(), TODAY, 4)["hours"].sum() == 0
    assert metrics.rolling_load(frame(), TODAY, 7)["Last 7 days"].sum() == 0
    assert metrics.balance(frame(), TODAY)["last_7"].sum() == 0


def test_recent_average_needs_enough_days():
    daily = pd.DataFrame({"day": pd.date_range("2030-03-12", "2030-03-15"), "hrv": [1, 2, 3, None]})
    assert metrics.recent_average(daily, "hrv", TODAY, 6) == 2
    assert metrics.recent_average(daily, "hrv", TODAY, 7) is None


@pytest.mark.parametrize(
    ("key", "sport"),
    [
        ("track_running", "Run"),
        ("ultra_run", "Run"),
        ("obstacle_run", "Run"),
        ("e_bike_fitness", "Bike"),
        ("e_bike_mountain", "Bike"),
        ("cyclocross", "Bike"),
        ("virtual_ride", "Bike"),
        ("open_water_swimming", "Swim"),
        ("indoor_climbing", "Other"),
        ("strength_training", "Strength"),
    ],
)
def test_sports(key, sport):
    assert sport_of(key) == sport


def test_recent_days_shows_a_missing_day_as_a_gap():
    daily = pd.DataFrame(
        {"day": pd.to_datetime(["2030-03-01", "2030-03-12", "2030-03-14"]), "hrv": [1.0, 2.0, 3.0]}
    )
    recent = metrics.recent_days(daily, TODAY, 5)
    assert recent["day"].dt.day.tolist() == [12, 13, 14]
    assert recent["hrv"].isna().tolist() == [False, True, False]
    assert metrics.recent_days(daily, TODAY, 1).empty


WEEK = PlannedWeek.model_validate(
    {
        "start": date(2030, 3, 11),
        "swim": 1,
        "bike": 0,
        "run": 1,
        "strength": 1.5,
        "class": 1,
        "longest_run_km": 8,
    }
)


def typed(*rows: tuple[str, str, float | None, float | None]) -> pd.DataFrame:
    data = pd.DataFrame(rows, columns=["started_at", "type", "duration_s", "distance_m"])
    return data.assign(
        started_at=pd.to_datetime(data["started_at"]),
        sport=data["type"].map(sport_of),
        duration_s=data["duration_s"].astype("float64"),
        distance_m=data["distance_m"].astype("float64"),
    )


def test_week_progress_compares_the_plan_with_that_week_only():
    done = typed(
        ("2030-03-10 23:59", "running", 3600, None),  # Sunday before
        ("2030-03-11 00:00", "running", 1800, None),
        ("2030-03-12 08:00", "strength_training", 7200, None),
        ("2030-03-16 09:00", "hiit", 1800, None),
        ("2030-03-17 23:00", "indoor_cardio", 900, None),
        ("2030-03-13 09:00", "pilates", 3600, None),
        ("2030-03-14 09:00", "running", None, None),
        ("2030-03-18 00:00", "lap_swimming", 3600, None),  # Monday after
    )
    progress = metrics.week_progress(done, WEEK)
    assert progress["done"].to_dict() == {
        "Swim": 0,
        "Bike": 0,
        "Run": 0.5,
        "Strength": 2,
        "Class": 0.75,
    }
    assert progress["left"].to_list() == [1, 0, 0.5, 0, 0.25]
    assert metrics.unplanned_hours(done, WEEK).to_dict() == {"pilates": 1}


def test_week_progress_without_activities():
    assert metrics.week_progress(typed(), WEEK)["done"].to_list() == [0] * 5
    assert metrics.unplanned_hours(typed(), WEEK).empty
    assert metrics.run_limit_km(typed(), TODAY) is None


@pytest.mark.parametrize(
    ("day", "metres", "limit"),
    [
        ("2030-02-14", 10_000, 11.0),  # The 30th day, today included
        ("2030-02-13", 10_000, 4.4),
        ("2030-03-15", 7_700, 8.4),  # 8.47, never rounded up
        ("2030-03-16", 10_000, 4.4),
    ],
)
def test_run_limit_uses_the_longest_run_of_30_days(day, metres, limit):
    runs = typed(
        (f"{day} 18:00", "running", 3600, metres),
        ("2030-03-01 08:00", "treadmill_running", 1800, 4_000),
        ("2030-03-02 08:00", "road_biking", 7200, 50_000),
        ("2030-03-03 08:00", "running", 1800, None),
    )
    assert metrics.run_limit_km(runs, TODAY) == limit
