from datetime import date

import pandas as pd
import pytest

from fitness_dashboard import metrics
from fitness_dashboard.config import ConfigError, load_races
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


def test_races_are_sorted_and_checked(tmp_path):
    path = tmp_path / "races.toml"
    assert load_races(path) == []
    path.write_text('[[race]]\nname="B"\ndate=2030-06-01\n[[race]]\nname="A"\ndate=2030-05-01\n')
    assert [r.name for r in load_races(path)] == ["A", "B"]
    path.write_text('[[race]]\nname="B"\ndate="2030-06-01"\n')
    with pytest.raises(ConfigError):
        load_races(path)
