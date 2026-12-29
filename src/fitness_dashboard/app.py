"""Puts the pieces together for each command."""

import logging
import subprocess
import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

from fitness_dashboard import config, garmin
from fitness_dashboard.analysis import WeekReview
from fitness_dashboard.analysis.facts import WeekFacts
from fitness_dashboard.export.workouts import WorkoutExport
from fitness_dashboard.failures import NothingToExport, NothingToReview
from fitness_dashboard.garmin import GarminSource
from fitness_dashboard.ingestion.sync import ActivitySync, DailySync, SyncReport
from fitness_dashboard.store.storage import Storage

log = logging.getLogger(__name__)


def run_sync(since: date | None) -> None:
    # Pyright can't see that the key is read from the environment.
    settings = config.Settings()  # pyright: ignore[reportCallIssue]
    key = settings.garmin_personal_api_key.get_secret_value()
    config.DATA.mkdir(mode=0o700, exist_ok=True)
    with garmin.connect(key, config.TOKEN_CACHE) as source, Storage(config.DB_PATH) as storage:
        report = sync_all(source, storage, date.today(), since)
        storage.record_sync(datetime.now(), report.problems)


def sync_all(
    source: GarminSource, storage: Storage, today: date, since: date | None = None
) -> SyncReport:
    # Health first, so that checking for deleted activities cannot hold it up.
    daily = DailySync(source, storage).run(today, since)
    activities = ActivitySync(source, storage).run(today, since)
    report = SyncReport(activities=activities, daily=daily)
    for problem in report.problems:
        log.warning(problem)
    return report


def review_week(today: date, day: date | None = None) -> WeekFacts:
    """The facts for the week with this day, or for the last week that is over."""
    plan, races = config.load_plan(), config.load_races()
    day = day or today - timedelta(today.weekday() + 1)  # Last Sunday.
    week = plan.week_of(day)
    if week is None:
        raise NothingToReview(f"{day} is not in your plan. Choose a day that is, with --week.")
    if week.start > today:
        raise NothingToReview(f"The week of {week.start} has not started yet.")
    with Storage(config.DB_PATH) as storage:
        activities, daily, synced = storage.activities(), storage.daily(), storage.last_sync()
    return WeekReview(activities, daily, plan, races, synced, week, today).facts()


def export_workouts(today: date, day: date | None = None) -> list[Path]:
    """Files for the week with this day, or for the current week. Before the plan, its first."""
    plan = config.load_plan()
    if not plan.weeks:
        raise NothingToExport("There is no plan yet. The README says how to write one.")
    week = plan.week_of(day) if day else plan.weeks[plan.position(today)]
    if week is None:
        raise NothingToExport(f"{day} is not in your plan. Choose a day that is, with --week.")
    config.DATA.mkdir(mode=0o700, exist_ok=True)
    paths = WorkoutExport(plan.sessions(week), datetime.now(UTC)).write(config.WORKOUTS)
    if not paths:
        raise NothingToExport(f"No session in the week of {week.start} has a workout.")
    return paths


def show_dashboard() -> int:
    page = Path(__file__).parent / "dashboard" / "main.py"
    command = [sys.executable, "-m", "streamlit", "run", str(page)]
    return subprocess.call(command, cwd=config.ROOT)
