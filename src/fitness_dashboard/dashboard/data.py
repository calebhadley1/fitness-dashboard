"""Loads what the pages show from the database."""

from datetime import date

from fitness_dashboard import config
from fitness_dashboard.metrics import RacePreparation, RecoveryHistory, TrainingHistory
from fitness_dashboard.models.results import LastSync
from fitness_dashboard.storage import Storage


def training(today: date) -> TrainingHistory:
    with Storage(config.DB_PATH) as storage:
        return TrainingHistory(storage.activities(), today)


def race_preparation(today: date) -> RacePreparation:
    with Storage(config.DB_PATH) as storage:
        return RacePreparation(storage.activities(), today)


def recovery(today: date) -> RecoveryHistory:
    with Storage(config.DB_PATH) as storage:
        return RecoveryHistory(storage.daily(), today)


def last_sync() -> LastSync | None:
    with Storage(config.DB_PATH) as storage:
        return storage.last_sync()
