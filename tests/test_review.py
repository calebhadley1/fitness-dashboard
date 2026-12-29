import json
from datetime import date, datetime, timedelta

import pytest
from typer.testing import CliRunner

from fitness_dashboard import app
from fitness_dashboard.cli import cli
from fitness_dashboard.failures import NothingToReview
from fitness_dashboard.store.records import Activity, Hrv, Sleep, Summary

MONDAY = date(2030, 3, 11)  # The week under review.
TODAY = MONDAY + timedelta(7)

WEEK = "{{start={}, swim=1, bike=0, run={}, strength=1, class=0, longest_run_km={}, note='{}'}}"
WEEKS = [("2030-03-04", 1, 6, ""), ("2030-03-11", 1, 7, ""), ("2030-03-18", 1.5, 9, "Longer")]
PLAN = f"""
easy_run_min_per_km = 6
[[phase]]
name = "Base"
weeks = [{", ".join(WEEK.format(*week) for week in WEEKS)}]
sessions = [
  {{ day = "Mon", name = "Lifting", part = "Strength" }},
  {{ day = "Tue", name = "Long run", part = "Run", longest_run = true }},
  {{ day = "Wed", name = "Easy run", part = "Run", at_least = 15 }},
  {{ day = "Sun", name = "Swim", part = "Swim" }},
]
"""


def activity(id: int, day: str, type: str, minutes: float, km: float | None = None) -> Activity:
    return Activity(
        id=id,
        started_at=datetime.fromisoformat(f"{day} 08:00"),
        type=type,
        name="Secret place",
        duration_s=minutes * 60,
        distance_m=km and km * 1000,
        raw={},
    )


@pytest.fixture
def storage(storage, tmp_path):
    (tmp_path / "plan.toml").write_text(PLAN)
    (tmp_path / "races.toml").write_text(
        '[[race]]\nname = "Past"\ndate = 2030-03-01\n[[race]]\nname = "Next"\ndate = 2030-03-28\n'
    )
    return storage


def test_the_facts_of_the_last_finished_week(storage):
    storage.save_activities(
        [
            activity(1, "2030-02-26", "running", 60, 10),  # Two weeks before
            activity(2, "2030-03-05", "running", 42, 6),
            activity(3, "2030-03-11", "strength_training", 90),  # Half an hour extra
            activity(4, "2030-03-14", "running", 30, 5),  # A day late
            activity(5, "2030-03-16", "pilates", 45),
            activity(6, "2030-03-18", "running", 90, 15),  # Today: after the week
        ]
    )
    storage.record_sync(datetime(2030, 3, 18, 7), ["Made-up problem."])
    facts = app.review_week(TODAY)

    assert (facts.start, facts.end) == (MONDAY, date(2030, 3, 17))
    assert facts.phase == "Base, week 2 of 3"
    assert (facts.planned_h, facts.done_of_plan_h, facts.done_of_plan_percent) == (3, 1.5, 50)
    parts = {p.part: (p.planned_h, p.done_h, p.missing_h) for p in facts.parts}
    assert parts["Strength"] == (1, 1.5, 0)
    assert parts["Run"] == (1, 0.5, 0.5)
    assert [(s.name, s.status, s.done_on, s.done_min) for s in facts.sessions] == [
        ("Lifting", "Done", MONDAY, 90),
        ("Long run", "Missed", None, None),
        ("Easy run", "Done", date(2030, 3, 14), 30),
        ("Swim", "Missed", None, None),
    ]
    assert facts.outside_the_plan_h == {"pilates": 0.75}
    assert (facts.long_run.planned_km, facts.long_run.longest_km) == (7, 5)
    assert [(w.planned_h, w.trained_h) for w in facts.weeks_before] == [
        (None, 0),
        (None, 0),
        (None, 1),
        (3, 0.7),
    ]
    assert [(w.start, w.note) for w in facts.weeks_after] == [(TODAY, "Longer")]
    assert [(r.name, r.days_left) for r in facts.races] == [("Next", 10)]
    assert facts.sync.covers_the_week
    assert facts.sync.problems == ["Made-up problem."]


@pytest.mark.parametrize(("longest_on", "limit"), [("2030-02-18", 11.0), ("2030-02-17", 5.5)])
def test_the_next_long_run_is_checked_for_its_own_day(storage, longest_on, limit):
    storage.save_activities(
        [
            activity(1, longest_on, "running", 60, 10),  # Tuesday the 19th minus 29 days, or 30
            activity(2, "2030-03-12", "running", 30, 5),
            activity(3, "2030-03-18", "running", 90, 15),  # After the week
        ]
    )
    following = app.review_week(TODAY).next_long_run
    assert following is not None
    assert (following.day, following.planned_km) == (date(2030, 3, 19), 9)
    assert following.limit_km == limit


def test_recovery_covers_only_the_week_and_the_days_before(storage):
    storage.save_daily(
        Hrv(day=MONDAY + timedelta(n), hrv=value, hrv_low=low, hrv_high=60)
        for n, (value, low) in enumerate(
            [(50, 45), (40, 45), (45, 45), (44, 45), (50, None), (None, 45), (51, 45), (10, 45)]
        )
    )
    storage.save_daily([Sleep(day=MONDAY, sleep_s=7 * 3600)])
    recovery = app.review_week(TODAY).recovery
    assert (recovery.hrv_nights, recovery.hrv_nights_below_range) == (5, 2)
    assert recovery.hrv_ms_7_days == 46.7  # 280 over the 6 nights with a value
    assert recovery.hrv_ms_28_days is None
    assert recovery.sleep_h_7_days is None


@pytest.mark.parametrize(
    ("synced", "status", "covered"),
    [(None, "Not synced yet", False), (17, "Not synced yet", False), (18, "Missed", True)],
)
def test_a_week_that_is_not_fully_synced_says_so(storage, synced, status, covered):
    if synced:
        storage.record_sync(datetime(2030, 3, synced, 20), [])
    facts = app.review_week(TODAY)
    assert facts.sessions[-1].status == status
    assert facts.sync.covers_the_week == covered


def test_a_week_can_be_chosen_by_any_of_its_days(storage):
    assert app.review_week(TODAY, date(2030, 3, 10)).start == date(2030, 3, 4)
    assert app.review_week(TODAY, TODAY).start == TODAY  # Under way
    with pytest.raises(NothingToReview, match="not started"):
        app.review_week(MONDAY, TODAY)
    with pytest.raises(NothingToReview, match="2030-03-03 is not in your plan"):
        app.review_week(MONDAY - timedelta(7))


def test_the_command_prints_the_facts_without_activity_names(storage, monkeypatch):
    storage.save_activities([activity(1, "2030-03-12", "running", 42, 7)])
    review_week = app.review_week
    monkeypatch.setattr(app, "review_week", lambda today, day: review_week(TODAY, day))
    result = CliRunner().invoke(cli, ["review", "--week", "2030-03-12"])
    assert result.exit_code == 0
    assert json.loads(result.stdout)["long_run"]["longest_km"] == 7
    assert "Secret place" not in result.stdout


def test_a_broken_plan_is_a_message(storage, tmp_path):
    (tmp_path / "plan.toml").write_text("[[phase]\n")
    result = CliRunner().invoke(cli, ["review"])
    assert result.exit_code == 1
    assert "plan.toml is not valid" in result.stderr


def test_averages_cover_exactly_7_and_28_days(storage):
    sunday = MONDAY + timedelta(6)
    for ago in range(29):
        value = 50 if ago < 7 else 40 if ago < 28 else 1000
        day = sunday - timedelta(ago)
        storage.save_daily(
            [
                Hrv(day=day, hrv=value),
                Summary(day=day, resting_hr=value),
                Sleep(day=day, sleep_s=value * 360),
            ]
        )
    recovery = app.review_week(TODAY).recovery
    assert (recovery.hrv_ms_7_days, recovery.hrv_ms_28_days) == (50, 42.5)
    assert (recovery.resting_hr_7_days, recovery.resting_hr_28_days) == (50, 42.5)
    assert (recovery.sleep_h_7_days, recovery.sleep_h_28_days) == (5, 4.2)  # 4.25 hours


def test_numbers_are_rounded_for_reading(storage):
    storage.save_activities(
        [
            activity(1, "2030-03-11", "strength_training", 60),
            activity(2, "2030-03-12", "running", 60, 7.04),
            activity(3, "2030-03-13", "lap_swimming", 50),
            activity(4, "2030-03-14", "pilates", 50),
        ]
    )
    facts = app.review_week(TODAY)
    assert (facts.done_of_plan_h, facts.done_of_plan_percent) == (2.83, 94)
    assert facts.outside_the_plan_h == {"pilates": 0.83}
    assert facts.long_run.longest_km == 7.0


def test_a_week_under_way_includes_today(storage):
    storage.save_activities([activity(1, str(TODAY), "running", 60, 8)])
    assert app.review_week(TODAY, TODAY).long_run.longest_km == 8


def test_the_three_weeks_after_are_listed(storage, tmp_path):
    starts = [str(MONDAY + timedelta(7 * n)) for n in range(5)]
    weeks = ", ".join(WEEK.format(start, 1, 6, "") for start in starts)
    (tmp_path / "plan.toml").write_text(f'[[phase]]\nname = "Base"\nweeks = [{weeks}]\n')
    after = app.review_week(TODAY).weeks_after
    assert [str(week.start) for week in after] == starts[1:4]
