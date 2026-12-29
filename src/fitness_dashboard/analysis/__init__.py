"""The numbers behind the pages, calculated from the stored data."""

from fitness_dashboard.analysis.race import RacePreparation
from fitness_dashboard.analysis.recovery import RecoveryHistory
from fitness_dashboard.analysis.review import WeekReview
from fitness_dashboard.analysis.season import SeasonProgress
from fitness_dashboard.analysis.training import TrainingHistory
from fitness_dashboard.analysis.week import WeekProgress

__all__ = [
    "RacePreparation",
    "RecoveryHistory",
    "SeasonProgress",
    "TrainingHistory",
    "WeekProgress",
    "WeekReview",
]
