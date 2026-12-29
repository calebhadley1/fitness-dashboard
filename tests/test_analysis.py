from datetime import date

import pandas as pd
import pytest

from fitness_dashboard.analysis import (
    RacePreparation,
    RecoveryHistory,
    SeasonProgress,
    TrainingHistory,
    WeekProgress,
)
from fitness_dashboard.planning.plan import Plan, PlannedWeek
from fitness_dashboard.planning.sessions import Part
from fitness_dashboard.sports import sport_of
from fitness_dashboard.store.frames import Daily, Frame

TODAY = date(2030, 3, 15)  # a Friday


def frame(*rows: tuple[str, str, float, float]) -> pd.DataFrame:
    data = pd.DataFrame(rows, columns=["started_at", "sport", "duration_s", "training_load"])
    return data.assign(
        started_at=pd.to_datetime(data["started_at"]),
        is_parent=pd.Series(False, index=data.index, dtype=bool),
    )


ACTIVITIES = frame(
    ("2030-03-10 23:30", "Run", 3600, 80),  # Sunday: the week before
    ("2030-03-11 06:00", "Run", 1800, 40),  # Monday: this week
    ("2030-03-15 06:00", "Strength", 3600, 60),
    ("2030-02-20 06:00", "Bike", 7200, 100),
)


def test_weekly_hours_split_on_monday_and_fill_gaps():
    hours = (
        TrainingHistory(ACTIVITIES, TODAY).weekly_hours(12).set_index(["week", "sport"])["hours"]
    )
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
    for activities in (race, race.iloc[[0, 3]]):
        hours = TrainingHistory(activities, TODAY).weekly_hours(1)["hours"]
        assert hours.sum() * 3600 == pytest.approx(7800)


def test_rolling_load_compares_the_week_with_the_month():
    last = TrainingHistory(ACTIVITIES, TODAY).rolling_load(30).iloc[-1]
    assert last["Last 7 days"] == 180
    assert last["4-week average"] == 70


def test_balance_reports_a_sport_never_done():
    rows = TrainingHistory(ACTIVITIES, TODAY).balance().set_index("sport")
    assert rows.loc["Run", "last_7"] == 1.5
    assert rows.loc["Bike", "weekly_avg"] == 0.5
    assert rows.loc["Bike", "days_since"] == 23
    assert pd.isna(rows.loc["Swim", "days_since"])


def test_balance_leaves_out_activities_dated_in_the_future():
    # A watch with a wrong clock can date one there.
    activities = frame(("2030-03-13 06:00", "Run", 3600, 80), ("2030-03-18 06:00", "Run", 7200, 80))
    run = TrainingHistory(activities, TODAY).balance().set_index("sport").loc["Run"]
    assert (run["last_7"], run["days_since"]) == (1, 2)


def test_metrics_accept_an_empty_history():
    assert TrainingHistory(frame(), TODAY).weekly_hours(4)["hours"].sum() == 0
    assert TrainingHistory(frame(), TODAY).rolling_load(7)["Last 7 days"].sum() == 0
    assert TrainingHistory(frame(), TODAY).balance()["last_7"].sum() == 0


def hrv(values: dict[str, float | None]) -> Frame[Daily]:
    """Health data with only HRV. The other columns are there, but empty."""
    data = pd.DataFrame({"day": list(values), "hrv": list(values.values())})
    return Daily.validate(data.reindex(columns=list(Daily.to_schema().columns)))


def test_recent_average_needs_enough_days():
    daily = hrv({"2030-03-12": 1, "2030-03-13": 2, "2030-03-14": 3, "2030-03-15": None})
    assert RecoveryHistory(daily, TODAY).average("hrv", 6) == 2
    assert RecoveryHistory(daily, TODAY).average("hrv", 7) is None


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


def test_recovery_leaves_out_the_days_after_today():
    history = RecoveryHistory(hrv({"2030-03-14": 1, "2030-03-15": 3, "2030-03-16": 50}), TODAY)
    assert history.average("hrv", 2) == 2
    assert history.recent_days(7)["day"].dt.day.to_list() == [14, 15]


def test_recent_days_shows_a_missing_day_as_a_gap():
    daily = hrv({"2030-03-01": 1, "2030-03-12": 2, "2030-03-14": 3})
    recent = RecoveryHistory(daily, TODAY).recent_days(5)
    assert recent["day"].dt.day.tolist() == [12, 13, 14]
    assert recent["hrv"].isna().tolist() == [False, True, False]
    assert RecoveryHistory(daily, TODAY).recent_days(1).empty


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
        is_parent=pd.Series(False, index=data.index, dtype=bool),
    )


def week_of(activities: pd.DataFrame) -> WeekProgress:
    return TrainingHistory(activities, TODAY).week(WEEK)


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
    progress = week_of(done).hours()
    assert progress["done"].to_dict() == {
        "Swim": 0,
        "Bike": 0,
        "Run": 0.5,
        "Strength": 2,
        "Class": 0.75,
    }
    assert progress["left"].to_list() == [1, 0, 0.5, 0, 0.25]
    assert week_of(done).unplanned_hours().to_dict() == {"pilates": 1}


def test_week_progress_without_activities():
    assert week_of(typed()).hours()["done"].to_list() == [0] * 5
    assert week_of(typed()).unplanned_hours().empty
    assert TrainingHistory(typed(), TODAY).run_limit_km() is None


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
    assert TrainingHistory(runs, TODAY).run_limit_km() == limit


def season_progress(today: date, synced_on: date) -> SeasonProgress:
    week = {"swim": 1, "bike": 0, "run": 1, "strength": 1, "class": 0, "longest_run_km": 5}
    weeks = [{"start": day, **week} for day in (date(2030, 3, 4), date(2030, 3, 11))]
    later = [{"start": date(2030, 3, 18), **week, "note": "Made-up note"}]
    plan = Plan.model_validate(
        {"phase": [{"name": "Base", "weeks": weeks}, {"name": "Build", "weeks": later}]}
    )
    activities = frame(
        ("2030-03-05 08:00", "Strength", 3 * 3600, 60),  # Two hours more than planned
        ("2030-03-06 08:00", "Run", 1800, 60),
        ("2030-03-12 08:00", "Run", 3600, 60),
    ).assign(type="made_up", distance_m=[None, 4000, 8000])
    return SeasonProgress(TrainingHistory(activities, today), plan, today, synced_on)


def season(today: date, synced_on: date, part: Part | None = None) -> pd.DataFrame:
    return season_progress(today, synced_on).weeks(part)


def test_season_counts_only_planned_hours_and_leaves_the_future_empty():
    weeks = season(TODAY, TODAY)
    assert weeks["planned"].to_list() == [3, 3, 3]
    assert weeks["done"].to_list()[:2] == [1.5, 1]
    assert pd.isna(weeks["done"].iloc[2])
    assert weeks["status"].to_list() == ["Over", "This week", "Ahead"]
    assert weeks["current"].to_list() == [False, True, False]
    assert weeks["phase"].to_list() == ["Base", "Base", "Build"]
    assert weeks["note"].to_list() == ["", "", "Made-up note"]


def test_season_of_one_part():
    weeks = season(TODAY, TODAY, "Strength")
    assert weeks["planned"].to_list() == [1, 1, 1]
    assert weeks["done"].to_list()[:2] == [1, 0]


@pytest.mark.parametrize(
    ("synced_on", "status", "empty"),
    [
        (date(2030, 3, 3), ["Not synced yet", "Not synced yet"], [True, True]),
        (date(2030, 3, 10), ["Partly synced", "Not synced yet"], [False, True]),
        (date(2030, 3, 11), ["Over", "This week"], [False, False]),
    ],
)
def test_season_does_not_take_an_old_sync_for_missed_training(synced_on, status, empty):
    weeks = season(TODAY, synced_on).iloc[:2]
    assert weeks["status"].to_list() == status
    assert weeks["done"].isna().to_list() == empty


def test_race_parts_use_the_longest_session_of_the_last_eight_weeks():
    # The first of the 56 days is January 19.
    sessions = frame(
        ("2030-01-18 08:00", "Run", 6000, 0),
        ("2030-01-19 08:00", "Run", 3000, 0),
        ("2030-03-01 08:00", "Run", 1500, 0),
        ("2030-03-16 08:00", "Run", 9000, 0),  # Tomorrow, from a wrong clock
        ("2030-01-01 08:00", "Bike", 3600, 0),
        ("2030-03-02 08:00", "Swim", 1200, 0),
    ).assign(type="made_up", distance_m=[20000, 9000, 5000, 30000, 25000, None])
    parts = RacePreparation(sessions, TODAY).parts({"Run": 10, "Bike": 40, "Swim": 1.5})
    run, bike, swim = parts.to_dict("records")
    assert (run["longest_km"], run["duration_s"]) == (9, 3000)
    assert run["day"] == pd.Timestamp("2030-01-19 08:00")
    assert run["last_day"] == pd.Timestamp("2030-03-01 08:00")
    assert pd.isna(bike["longest_km"])
    assert bike["last_day"] == pd.Timestamp("2030-01-01 08:00")
    assert pd.isna(swim["longest_km"])
    assert swim["last_day"] == pd.Timestamp("2030-03-02 08:00")


def test_a_run_counts_as_off_the_bike_when_it_starts_straight_after_a_ride():
    sessions = frame(
        ("2030-03-01 08:00", "Bike", 3600, 0),
        ("2030-03-01 09:20", "Run", 900, 0),
        ("2030-03-02 08:00", "Bike", 3600, 0),
        ("2030-03-02 10:00", "Run", 900, 0),  # An hour later
        ("2030-03-03 08:00", "Run", 900, 0),
        ("2030-03-03 08:20", "Bike", 3600, 0),  # The ride came second
    ).assign(type="made_up")
    assert RacePreparation(sessions, TODAY).runs_off_the_bike() == 1


def test_long_runs_stop_at_the_week_of_the_race():
    progress = season_progress(TODAY, TODAY)
    weeks = progress.long_runs(date(2030, 3, 18))  # The first day of the last week
    assert weeks["planned_km"].to_list() == [5, 5, 5]
    assert weeks["done_km"].to_list()[:2] == [4, 8]  # A longer run than planned counts in full.
    assert pd.isna(weeks["done_km"].iloc[2])
    assert len(progress.long_runs(date(2030, 3, 17))) == 2
    assert progress.long_runs(date(2030, 3, 3)).empty


def test_long_runs_are_empty_for_weeks_that_are_not_synced():
    weeks = season_progress(TODAY, date(2030, 3, 10)).long_runs(date(2030, 3, 31))
    assert weeks["done_km"].isna().to_list() == [False, True, True]
    assert weeks["status"].to_list() == ["Partly synced", "Not synced yet", "Ahead"]


def test_the_fastest_run_is_from_the_last_eight_weeks():
    sessions = frame(
        ("2030-01-18 08:00", "Run", 3000, 0),  # A day too old
        ("2030-03-01 08:00", "Run", 3000, 0),
        ("2030-03-08 08:00", "Run", 3000, 0),
        ("2030-03-09 08:00", "Run", 3000, 0),
        ("2030-03-10 08:00", "Bike", 3000, 0),
    ).assign(
        type="made_up",
        fastest_1km_s=[200.0, 300.0, 280.0, None, 90.0],
        fastest_10km_s=[2500.0, None, None, None, None],
    )
    preparation = RacePreparation(sessions, TODAY)
    assert preparation.fastest_run(1) == (280, date(2030, 3, 8))
    assert preparation.fastest_run(10) is None
