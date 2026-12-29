"""The facts about one week that a review of the plan starts from."""

from datetime import date, datetime

from pydantic import BaseModel, ConfigDict

from fitness_dashboard.analysis.matching import Status
from fitness_dashboard.planning.sessions import Part


class _Facts(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class PartFacts(_Facts):
    part: Part
    planned_h: float
    done_h: float
    missing_h: float


class SessionFacts(_Facts):
    day: date
    name: str
    part: Part
    planned_min: int
    status: Status
    done_on: date | None
    done_min: int | None


class ExtraFacts(_Facts):
    """Training that belongs to no session."""

    part: Part
    day: date
    minutes: int
    on_race_day: bool


class LongRunFacts(_Facts):
    planned_km: float
    longest_km: float | None  # None without a run that has a distance.


class NextLongRunFacts(_Facts):
    day: date  # The week's Monday, if the plan names no day.
    planned_km: float
    limit_km: float | None  # 10% above the longest run of the 30 days up to then.


class RecoveryFacts(_Facts):
    """Averages are None when fewer than half of the days have a value."""

    hrv_ms_7_days: float | None
    hrv_ms_28_days: float | None
    resting_hr_7_days: float | None
    resting_hr_28_days: float | None
    sleep_h_7_days: float | None
    sleep_h_28_days: float | None
    hrv_nights: int  # Of the last 7, those with a value and a usual range.
    hrv_nights_below_range: int


class PastWeekFacts(_Facts):
    start: date
    planned_h: float | None  # None before the plan started.
    trained_h: float  # All training, planned or not.


class ComingWeekFacts(_Facts):
    start: date
    phase: str
    planned_h: float
    longest_run_km: float
    note: str


class RaceFacts(_Facts):
    name: str
    day: date
    days_left: int  # From the day of the review.
    estimated: bool


class SyncFacts(_Facts):
    finished_at: datetime | None  # None if no sync ever finished.
    covers_the_week: bool  # Later training may still be missing if not.
    problems: list[str]


class WeekFacts(_Facts):
    start: date
    end: date
    phase: str
    note: str
    planned_h: float
    done_of_plan_h: float  # Extra time in one sport does not make up for another.
    done_of_plan_percent: int | None  # None if nothing was planned.
    parts: list[PartFacts]
    sessions: list[SessionFacts]
    extra: list[ExtraFacts]
    outside_the_plan_h: dict[str, float]  # By Garmin's activity type.
    long_run: LongRunFacts
    next_long_run: NextLongRunFacts | None
    recovery: RecoveryFacts
    weeks_before: list[PastWeekFacts]
    weeks_after: list[ComingWeekFacts]
    races: list[RaceFacts]
    sync: SyncFacts
