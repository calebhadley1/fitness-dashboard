"""The numbers behind the pages, calculated from the stored data."""

from fitness_dashboard.metrics.race import RacePreparation
from fitness_dashboard.metrics.recovery import RecoveryHistory
from fitness_dashboard.metrics.review import WeekReview
from fitness_dashboard.metrics.season import SeasonProgress
from fitness_dashboard.metrics.training import TrainingHistory
from fitness_dashboard.metrics.week import WeekProgress

__all__ = [
    "RacePreparation",
    "RecoveryHistory",
    "SeasonProgress",
    "TrainingHistory",
    "WeekProgress",
    "WeekReview",
]
