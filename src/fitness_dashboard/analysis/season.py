"""The whole season plan, beside what was done."""

from datetime import date

import pandas as pd

from fitness_dashboard.analysis.frames import LongRuns, SeasonWeeks
from fitness_dashboard.analysis.training import TrainingHistory
from fitness_dashboard.planning.plan import Plan, PlannedWeek
from fitness_dashboard.planning.sessions import Part
from fitness_dashboard.store.frames import Frame

NO_DATA = ("Ahead", "Not synced yet")  # The statuses of weeks that cannot have training yet.


class SeasonProgress:
    """Every week of the plan, seen from today with the training synced so far."""

    def __init__(self, training: TrainingHistory, plan: Plan, today: date, synced_on: date) -> None:
        self._training = training
        self._plan = plan
        self._today = today
        self._synced_on = synced_on

    def weeks(self, part: Part | None = None) -> Frame[SeasonWeeks]:
        """Planned hours, and how many of them were done, for one part of the plan or for all."""
        rows = []
        for phase in self._plan.phase:
            for week in phase.weeks:
                status = self._status(week)
                rows.append(
                    {
                        SeasonWeeks.week: week.start,
                        SeasonWeeks.phase: phase.name,
                        SeasonWeeks.note: week.note,
                        SeasonWeeks.planned: week.hours[part] if part else week.total,
                        SeasonWeeks.done: None if status in NO_DATA else self._done(week, part),
                        SeasonWeeks.status: status,
                        SeasonWeeks.current: week.start <= self._today <= week.end,
                    }
                )
        return SeasonWeeks.validate(pd.DataFrame(rows))

    def long_runs(self, race_day: date) -> Frame[LongRuns]:
        """The planned and the done longest run of each week, up to the week of a race."""
        rows = []
        for week in self._plan.weeks:
            if week.start > race_day:
                break
            status = self._status(week)
            rows.append(
                {
                    LongRuns.week: week.start,
                    LongRuns.planned_km: week.longest_run_km,
                    LongRuns.done_km: None
                    if status in NO_DATA
                    else self._training.longest_run_km(week.start, week.end),
                    LongRuns.status: status,
                }
            )
        columns = list(LongRuns.to_schema().columns)
        return LongRuns.validate(pd.DataFrame(rows, columns=columns))

    def _done(self, week: PlannedWeek, part: Part | None) -> float:
        progress = self._training.week(week)
        return float(progress.counted_hours()[part]) if part else progress.done_of_plan()

    def _status(self, week: PlannedWeek) -> str:
        if self._today < week.start:
            return "Ahead"
        if self._synced_on < week.start:
            return "Not synced yet"
        if self._today <= week.end:
            return "This week"
        # A sync on the last day can miss that evening's training.
        return "Over" if self._synced_on > week.end else "Partly synced"
