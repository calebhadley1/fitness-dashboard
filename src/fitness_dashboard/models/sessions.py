"""The sessions of a week, sized from the week's hours."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Annotated, Literal, Self, get_args

from pydantic import BaseModel, Field, model_validator

type Part = Literal["Swim", "Bike", "Run", "Strength", "Class"]
PARTS: list[Part] = list(get_args(Part.__value__))

type Weekday = Literal["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
WEEKDAYS: list[Weekday] = list(get_args(Weekday.__value__))

SHORTEST = 5  # Minutes. Less than this is not worth a session of its own.


@dataclass(frozen=True)
class PlannedSession:
    """One session on one day."""

    day: date
    name: str
    part: Part
    minutes: int
    run_km: float | None  # Only for the week's longest run.
    steps: str


type Status = Literal["Done", "Partly done", "Missed", "Not synced yet", "Today", "To do"]


@dataclass(frozen=True)
class Training:
    """Everything done for one part of the plan on one day."""

    part: Part
    day: date
    minutes: float


@dataclass(frozen=True)
class SessionResult:
    planned: PlannedSession
    done: Training | None

    def status(self, today: date, synced_on: date) -> Status:
        if self.done:
            return "Done" if self.done.minutes * 2 >= self.planned.minutes else "Partly done"
        if self.planned.day < today:
            # Until a later day's sync, the session may have been done without showing up here.
            return "Missed" if self.planned.day < synced_on else "Not synced yet"
        return "Today" if self.planned.day == today else "To do"


@dataclass(frozen=True)
class WeekResult:
    sessions: list[SessionResult]
    extra: list[Training]  # Belongs to no session.
    race: list[Training]  # On a race day, and not planned as a session.


class Session(BaseModel, frozen=True, extra="forbid"):
    """A session as written in plan.toml, without a length of its own."""

    day: Weekday
    name: str
    part: Part
    share: Annotated[float, Field(gt=0, le=1)] = 1  # Of the hours its part has that week.
    at_least: Annotated[int, Field(ge=0)] = 0  # Minutes. Left out of a week that has less for it.
    longest_run: bool = False  # Sized by the week's longest run. The other runs share the rest.
    steps: str = ""

    @model_validator(mode="after")
    def _longest_run_is_a_run(self) -> Self:
        if self.longest_run and self.part != "Run":
            raise ValueError(f"{self.name} has longest_run, but its part is {self.part}")
        return self


def check(sessions: list[Session]) -> None:
    """Raise ValueError if these cannot make up one week."""
    for part in PARTS:
        mine = [s for s in sessions if s.part == part]
        if len({s.day for s in mine}) < len(mine):
            raise ValueError(f"{part} has two sessions on one day")
        if sum(s.longest_run for s in mine) > 1:
            raise ValueError("two sessions have longest_run")
        shares = [s.share for s in mine if not s.longest_run]
        if shares and abs(sum(shares) - 1) > 0.01:
            raise ValueError(f"the shares of {part} add up to {sum(shares):.2f}, not 1")


def size(
    sessions: Iterable[Session],
    monday: date,
    hours: Mapping[Part, float],
    longest_run_km: float,
    easy_pace: float,
) -> list[PlannedSession]:
    """Divide each part's hours over its sessions, in the order of the days."""
    sessions = sorted(sessions, key=lambda s: WEEKDAYS.index(s.day))
    minutes: dict[Session, int] = {}
    for part, planned in hours.items():
        mine = [s for s in sessions if s.part == part]
        minutes |= _divide(mine, round(planned * 60), round_to_5(longest_run_km * easy_pace))
    return [
        PlannedSession(
            day=monday + timedelta(WEEKDAYS.index(s.day)),
            name=s.name,
            part=s.part,
            minutes=minutes[s],
            run_km=(longest_run_km or None) if s.longest_run else None,
            steps=s.steps,
        )
        for s in sessions
        if s in minutes
    ]


def round_to_5(minutes: float) -> int:
    return 5 * round(minutes / 5)


def _divide(sessions: list[Session], total: int, long_run: int) -> dict[Session, int]:
    """Minutes for each session that fits. They always add up to the total."""
    if not total or not sessions:
        return {}
    first = [s for s in sessions if s.longest_run and long_run]
    rest = [s for s in sessions if not s.longest_run]
    left = max(total - long_run, 0) if first else total
    others = [s for s in rest if left * s.share >= max(s.at_least, SHORTEST)]
    if not others:
        # Everything goes into one session: the longest run, or the one with the largest share.
        return {max(first or rest or sessions, key=lambda s: s.share): total}
    minutes = {s: long_run for s in first}
    shares = sum(s.share for s in others)
    share = used = 0
    for session in others:
        # Rounding the running total keeps every length above zero.
        share += session.share
        up_to = left if session is others[-1] else round_to_5(left * share / shares)
        minutes[session] = up_to - used
        used = up_to
    return minutes
