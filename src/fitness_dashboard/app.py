"""Puts the pieces together for each command."""

import subprocess
import sys
from datetime import date, datetime
from pathlib import Path

from fitness_dashboard import config, garmin
from fitness_dashboard.storage import Storage
from fitness_dashboard.sync import Sync


def run_sync(since: date | None) -> None:
    key = config.api_key()
    config.DATA.mkdir(mode=0o700, exist_ok=True)
    with garmin.connect(key, config.TOKEN_CACHE) as client, Storage(config.DB_PATH) as storage:
        problems = Sync(client, storage).run(date.today(), since)
        storage.record_sync(datetime.now(), problems)


def show_dashboard() -> int:
    page = Path(__file__).with_name("dashboard.py")
    command = [sys.executable, "-m", "streamlit", "run", str(page)]
    return subprocess.call(command, cwd=config.ROOT)
