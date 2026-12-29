from datetime import date

import pandas as pd
import pytest
from tables import activities, daily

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
from fitness_dashboard.store.frames import Activities, Daily, Frame
from fitness_dashboard.store.records import Hrv

TODAY = date(2030, 3, 15)  # a Friday


ACTIVITIES = activities(
    ("2030-03-10 23:30", "running", 3600, None, 80),  # Sunday: the week before
    ("2030-03-11 06:00", "running", 1800, None, 40),  # Monday: this week
    ("2030-03-15 06:00", "strength_training", 3600, None, 60),
    ("2030-02-20 06:00", "road_biking", 7200, None, 100),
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
    race = [
        ("2030-03-15 08:00", "multi_sport", 7200, None, 200, {"isParent": True}),  # The whole race
        ("2030-03-15 08:00", "lap_swimming", 1800, None, 50),
        ("2030-03-15 08:30", "running", 5400, None, 150),
        ("2030-03-15 18:00", "running", 600, None, 10),  # A separate jog that evening
    ]
    for rows in (race, [race[0], race[3]]):
        hours = TrainingHistory(activities(*rows), TODAY).weekly_hours(1)["hours"]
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
    runs = activities(
        ("2030-03-13 06:00", "running", 3600),
        ("2030-03-18 06:00", "running", 7200),
    )
    run = TrainingHistory(runs, TODAY).balance().set_index("sport").loc["Run"]
    assert (run["last_7"], run["days_since"]) == (1, 2)


def test_metrics_accept_an_empty_history():
    assert TrainingHistory(activities(), TODAY).weekly_hours(4)["hours"].sum() == 0
    assert TrainingHistory(activities(), TODAY).rolling_load(7)["Last 7 days"].sum() == 0
    assert TrainingHistory(activities(), TODAY).balance()["last_7"].sum() == 0


def hrv(values: dict[str, float | None]) -> Frame[Daily]:
    """Health data with only HRV."""
    return daily(Hrv(day=date.fromisoformat(day), hrv=value) for day, value in values.items())


def test_recent_average_needs_enough_days():
    nights = hrv({"2030-03-12": 1, "2030-03-13": 2, "2030-03-14": 3, "2030-03-15": None})
    assert RecoveryHistory(nights, TODAY).average("hrv", 6) == 2
    assert RecoveryHistory(nights, TODAY).average("hrv", 7) is None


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
    nights = hrv({"2030-03-01": 1, "2030-03-12": 2, "2030-03-14": 3})
    recent = RecoveryHistory(nights, TODAY).recent_days(5)
    assert recent["day"].dt.day.tolist() == [12, 13, 14]
    assert recent["hrv"].isna().tolist() == [False, True, False]
    assert RecoveryHistory(nights, TODAY).recent_days(1).empty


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


def week_of(done: Frame[Activities]) -> WeekProgress:
    return TrainingHistory(done, TODAY).week(WEEK)


def test_week_progress_compares_the_plan_with_that_week_only():
    done = activities(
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
    assert week_of(activities()).hours()["done"].to_list() == [0] * 5
    assert week_of(activities()).unplanned_hours().empty
    assert TrainingHistory(activities(), TODAY).run_limit_km() is None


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
    runs = activities(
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
    done = activities(
        ("2030-03-05 08:00", "strength_training", 3 * 3600),  # Two hours more than planned
        ("2030-03-06 08:00", "running", 1800, 4000),
        ("2030-03-12 08:00", "running", 3600, 8000),
    )
    return SeasonProgress(TrainingHistory(done, today), plan, today, synced_on)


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
    sessions = activities(
        ("2030-01-18 08:00", "running", 6000, 20000),
        ("2030-01-19 08:00", "running", 3000, 9000),
        ("2030-03-01 08:00", "running", 1500, 5000),
        ("2030-03-16 08:00", "running", 9000, 30000),  # Tomorrow, from a wrong clock
        ("2030-01-01 08:00", "road_biking", 3600, 25000),
        ("2030-03-02 08:00", "lap_swimming", 1200),
    )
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
    sessions = activities(
        ("2030-03-01 08:00", "road_biking", 3600),
        ("2030-03-01 09:20", "running", 900),
        ("2030-03-02 08:00", "road_biking", 3600),
        ("2030-03-02 10:00", "running", 900),  # An hour later
        ("2030-03-03 08:00", "running", 900),
        ("2030-03-03 08:20", "road_biking", 3600),  # The ride came second
    )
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


def fastest(start: str, type: str, km_1: float | None = None, km_10: float | None = None):
    times = {"fastestSplit_1000": km_1, "fastestSplit_10000": km_10}
    return start, type, 3000, None, None, times


def test_the_fastest_run_is_from_the_last_eight_weeks():
    sessions = activities(
        fastest("2030-01-18 08:00", "running", km_1=200, km_10=2500),  # A day too old
        fastest("2030-03-01 08:00", "running", km_1=300),
        fastest("2030-03-08 08:00", "running", km_1=280),
        fastest("2030-03-09 08:00", "running"),
        fastest("2030-03-10 08:00", "road_biking", km_1=90),
    )
    preparation = RacePreparation(sessions, TODAY)
    assert preparation.fastest_run(1) == (280, date(2030, 3, 8))
    assert preparation.fastest_run(10) is None


@pytest.mark.parametrize(
    ("day", "last_7", "weekly_avg"),
    [
        ("2030-03-15", 4, 1),  # Today
        ("2030-03-09", 4, 1),  # The 7th day, today included
        ("2030-03-08", 0, 1),
        ("2030-02-16", 0, 1),  # The 28th day
        ("2030-02-15", 0, 0),
    ],
)
def test_the_last_7_and_28_days_include_today(day, last_7, weekly_avg):
    history = TrainingHistory(activities((f"{day} 23:30", "running", 4 * 3600, None, 40)), TODAY)
    run = history.balance().set_index("sport").loc["Run"]
    assert (run["last_7"], run["weekly_avg"]) == (last_7, weekly_avg)
    load = history.rolling_load(1).iloc[0]
    assert (load["Last 7 days"], load["4-week average"]) == (last_7 * 10, weekly_avg * 10)


def test_a_missing_duration_adds_no_time():
    done = activities(("2030-03-15 08:00", "running", None), ("2030-03-15 09:00", "pilates", None))
    assert TrainingHistory(done, TODAY).weekly_hours(1)["hours"].sum() == 0
    assert TrainingHistory(done, TODAY).balance()["last_7"].sum() == 0
    assert week_of(done).unplanned_hours().to_dict() == {"pilates": 0}


@pytest.mark.parametrize(
    ("leg", "hours"),
    [
        ("2030-03-15 08:00", 1),  # With the race: only the leg counts
        ("2030-03-15 09:59", 1),
        ("2030-03-15 10:00", 3),  # The race is over, so this is another run
        ("2030-03-15 07:59", 3),
    ],
)
def test_a_leg_starts_during_its_race(leg, hours):
    race = ("2030-03-15 08:00", "multi_sport", 7200, None, None, {"isParent": True})
    done = activities(race, (leg, "running", 3600))
    assert TrainingHistory(done, TODAY).weekly_hours(1)["hours"].sum() == hours


@pytest.mark.parametrize(
    ("run", "counted"),
    [("08:59", 0), ("09:00", 1), ("09:30", 1), ("09:31", 0)],
)
def test_a_run_off_the_bike_starts_within_30_minutes(run, counted):
    done = activities(
        ("2030-03-15 08:00", "road_biking", 3600), (f"2030-03-15 {run}", "running", 900)
    )
    assert RacePreparation(done, TODAY).runs_off_the_bike() == counted


def test_a_race_part_was_last_trained_today():
    done = activities(("2030-03-15 08:00", "running", 3600, 5000))
    part = RacePreparation(done, TODAY).parts({"Run": 10}).iloc[0]
    assert part["last_day"] == pd.Timestamp("2030-03-15 08:00")


@pytest.mark.parametrize(
    ("today", "statuses"),
    [
        (date(2030, 3, 10), ["This week", "Ahead", "Ahead"]),  # Sunday
        (date(2030, 3, 11), ["Over", "This week", "Ahead"]),  # Monday
    ],
)
def test_a_week_of_the_season_runs_from_monday_to_sunday(today, statuses):
    assert season(today, today)["status"].to_list() == statuses
