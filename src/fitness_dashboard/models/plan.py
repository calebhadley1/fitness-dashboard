"""The season plan: hours per sport for each week."""

from datetime import date, timedelta
from itertools import pairwise
from typing import Annotated, Literal, Self, get_args

from pydantic import BaseModel, ConfigDict, Field, model_validator

type Part = Literal["Swim", "Bike", "Run", "Strength", "Class"]
PARTS: list[Part] = list(get_args(Part.__value__))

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


class Plan(BaseModel):
    """The contents of plan.toml, where each phase is a `[[phase]]` table."""

    model_config = ConfigDict(extra="forbid")

    rules: list[str] = []
    phase: list[Phase] = []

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

    def phase_label(self, week: PlannedWeek) -> str:
        phase = next(phase for phase in self.phase if week in phase.weeks)
        return f"{phase.name}, week {phase.weeks.index(week) + 1} of {len(phase.weeks)}"
