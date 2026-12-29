"""The season plan: hours per sport for each week, and the sessions that fill them."""

from datetime import date, timedelta
from itertools import pairwise
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from fitness_dashboard import units
from fitness_dashboard.planning.sessions import (
    Part,
    PlannedSession,
    Session,
    check,
    round_to_5,
    size,
)

type Hours = Annotated[float, Field(ge=0, allow_inf_nan=False)]


class PlannedWeek(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    start: Annotated[date, Field(strict=True)]  # A Monday.
    swim: Hours
    bike: Hours
    run: Hours
    strength: Hours
    group_class: Annotated[Hours, Field(alias="class")]
    longest_run_km: Hours
    note: str = ""
    sessions: list[Session] = []  # Instead of the phase's, for a race or a test.

    @property
    def end(self) -> date:
        return self.start + timedelta(6)

    @property
    def hours(self) -> dict[Part, float]:
        return {
            "Swim": self.swim,
            "Bike": self.bike,
            "Run": self.run,
            "Strength": self.strength,
            "Class": self.group_class,
        }

    @property
    def total(self) -> float:
        return sum(self.hours.values())


class Phase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    weeks: Annotated[list[PlannedWeek], Field(min_length=1)]
    sessions: list[Session] = []  # Repeated every week.

    def sessions_of(self, week: PlannedWeek) -> list[Session]:
        return week.sessions or self.sessions

    @model_validator(mode="after")
    def _sessions_fill_the_weeks(self) -> Self:
        for week in self.weeks:
            sessions = self.sessions_of(week)
            if not sessions:
                continue
            try:
                check(sessions)
            except ValueError as e:
                raise ValueError(f"week of {week.start}: {e}") from e
            for part, hours in week.hours.items():
                if hours and part not in {s.part for s in sessions}:
                    raise ValueError(f"week of {week.start}: no session for {part}")
        return self


class Plan(BaseModel):
    """The contents of plan.toml, where each phase is a `[[phase]]` table."""

    model_config = ConfigDict(extra="forbid")

    rules: list[str] = []
    phase: list[Phase] = []
    # Turns the longest run's distance into time.
    easy_run_min_per_km: Annotated[float, Field(gt=0, allow_inf_nan=False)] | None = None

    @model_validator(mode="after")
    def _longest_runs_fit(self) -> Self:
        for phase in self.phase:
            for week in phase.weeks:
                if not any(s.longest_run for s in phase.sessions_of(week)):
                    continue
                if self.easy_run_min_per_km is None:
                    raise ValueError("a session with longest_run needs easy_run_min_per_km")
                needed = round_to_5(week.longest_run_km * self.easy_run_min_per_km)
                planned = round(week.run * 60)
                if needed > planned:
                    raise ValueError(
                        f"week of {week.start}: a run of "
                        f"{units.distance(week.longest_run_km)} takes about "
                        f"{units.minutes(needed)} at your easy pace, "
                        f"but the week has {units.minutes(planned)} of running"
                    )
        return self

    @model_validator(mode="after")
    def _weeks_follow_each_other(self) -> Self:
        weeks = self.weeks
        if weeks and weeks[0].start.weekday() != 0:
            raise ValueError(f"the first week starts on {weeks[0].start}, which is not a Monday")
        for before, after in pairwise(weeks):
            if after.start != before.start + timedelta(7):
                raise ValueError(f"the week after {before.start} starts on {after.start}")
        return self

    @property
    def weeks(self) -> list[PlannedWeek]:
        return [week for phase in self.phase for week in phase.weeks]

    def position(self, today: date) -> int:
        """The index of today's week, or of the nearest one before or after the plan."""
        weeks_in = (today - self.weeks[0].start).days // 7
        return min(max(weeks_in, 0), len(self.weeks) - 1)

    def week_of(self, day: date) -> PlannedWeek | None:
        return next((week for week in self.weeks if week.start <= day <= week.end), None)

    def phase_label(self, week: PlannedWeek) -> str:
        phase = self._phase(week)
        return f"{phase.name}, week {phase.weeks.index(week) + 1} of {len(phase.weeks)}"

    def sessions(self, week: PlannedWeek) -> list[PlannedSession]:
        """The week's sessions with their lengths, or none if the plan only has hours."""
        return size(
            self._phase(week).sessions_of(week),
            week.start,
            week.hours,
            week.longest_run_km,
            self.easy_run_min_per_km or 0,
        )

    def _phase(self, week: PlannedWeek) -> Phase:
        return next(phase for phase in self.phase if week in phase.weeks)
