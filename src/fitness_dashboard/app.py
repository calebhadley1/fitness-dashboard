"""Puts the pieces together for each command."""

import logging
import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from fitness_dashboard import config, garmin
from fitness_dashboard.garmin import GarminSource
from fitness_dashboard.models.results import SyncReport
from fitness_dashboard.storage import Storage
from fitness_dashboard.sync import ActivitySync, DailySync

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


def show_dashboard() -> int:
    page = Path(__file__).parent / "dashboard" / "main.py"
    command = [sys.executable, "-m", "streamlit", "run", str(page)]
    return subprocess.call(command, cwd=config.ROOT)
