"""One week's training, compared with its plan."""

from collections.abc import Collection
from datetime import date

import pandas as pd

from fitness_dashboard.analysis.frames import PartHours
from fitness_dashboard.analysis.matching import Training, WeekResult
from fitness_dashboard.planning.plan import PlannedWeek
from fitness_dashboard.planning.sessions import PARTS, Part, PlannedSession
from fitness_dashboard.sports import CLASS_TYPES
from fitness_dashboard.store.frames import Activities, Frame


class WeekProgress:
    """`TrainingHistory.week` makes one from the activities of the planned week."""

    def __init__(self, activities: Frame[Activities], planned: PlannedWeek) -> None:
        self._activities = activities
        self._planned = planned
        # The part of the plan each activity counts for. "Other" has none.
        self._part = activities[Activities.sport].mask(
            activities[Activities.type].isin(CLASS_TYPES), "Class"
        )

    def hours(self) -> Frame[PartHours]:
        """Planned and done hours for each part of the plan."""
        hours = self._activities[Activities.duration_s].fillna(0) / 3600
        done = hours.groupby(self._part).sum().reindex(PARTS, fill_value=0.0)
        planned = pd.Series(self._planned.hours).reindex(PARTS)
        left = (planned - done).clip(lower=0)
        table = pd.DataFrame(
            {PartHours.planned: planned, PartHours.done: done, PartHours.left: left}
        )
        return PartHours.validate(table.rename_axis(PartHours.part))

    def done_of_plan(self) -> float:
        """Planned hours that were done. Extra time in one sport does not make up for another."""
        return float(self.counted_hours().sum())

    def counted_hours(self) -> pd.Series:
        """For each part of the plan, the planned hours that were done."""
        hours = self.hours()
        return hours[PartHours.planned] - hours[PartHours.left]

    def unplanned_hours(self) -> pd.Series:
        """Hours of each activity type that the plan has no place for."""
        other = self._activities[~self._part.isin(PARTS)]
        return (other[Activities.duration_s].fillna(0) / 3600).groupby(other[Activities.type]).sum()

    def sessions(
        self, planned: list[PlannedSession], race_days: Collection[date] = ()
    ) -> WeekResult:
        """What was done for each session, on its own day or on another day that week."""
        return WeekResult.match(planned, self._training_per_day(), race_days)

    def _training_per_day(self) -> list[Training]:
        """Together per day, so a warm-up recorded on its own is not taken for the session."""
        minutes: dict[tuple[Part, date], float] = {}
        for part, start, seconds in zip(
            self._part,
            self._activities[Activities.started_at],
            self._activities[Activities.duration_s],
            strict=True,
        ):
            if part in PARTS and pd.notna(seconds):
                key = (part, start.date())
                minutes[key] = minutes.get(key, 0) + seconds / 60
        return [Training(part, day, total) for (part, day), total in minutes.items()]
