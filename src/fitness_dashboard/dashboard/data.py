"""Loads what the pages show from the database."""

import pandas as pd

from fitness_dashboard import config, metrics
from fitness_dashboard.storage import LastSync, Storage


def activities() -> pd.DataFrame:
    with Storage(config.DB_PATH) as storage:
        return metrics.count_races_once(storage.activities())


def daily() -> pd.DataFrame:
    with Storage(config.DB_PATH) as storage:
        return metrics.with_sleep_hours(storage.daily())


def last_sync() -> LastSync | None:
    with Storage(config.DB_PATH) as storage:
        return storage.last_sync()
