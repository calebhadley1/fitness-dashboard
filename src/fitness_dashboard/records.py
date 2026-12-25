"""Garmin's records, checked as they arrive. Field names on the right are Garmin's."""

from datetime import date
from typing import Annotated, Any, Self

from pydantic import AliasChoices, AliasPath, BaseModel, Field, NaiveDatetime

Number = Annotated[float, Field(allow_inf_nan=False)]


class Record(BaseModel):
    raw: dict[str, Any] = Field(repr=False)

    @classmethod
    def read(cls, raw: Any) -> Self:
        """Check one record. Raises pydantic's ValidationError, a ValueError, if it is unusable."""
        return cls.model_validate({**raw, "raw": raw} if isinstance(raw, dict) else raw)


class Activity(Record):
    id: Annotated[int, Field(gt=0, lt=2**63, alias="activityId")]
    started_at: NaiveDatetime = Field(alias="startTimeLocal")
    type: str = Field(validation_alias=AliasPath("activityType", "typeKey"))
    name: str | None = Field(None, alias="activityName")
    duration_s: Number | None = Field(None, alias="duration")
    distance_m: Number | None = Field(None, alias="distance")
    avg_hr: Number | None = Field(None, alias="averageHR")
    avg_power: Number | None = Field(None, alias="avgPower")
    training_load: Number | None = Field(None, alias="activityTrainingLoad")


class Daily(Record):
    """One kind of daily record. Its other fields are columns of the daily table."""

    day: date = Field(alias="calendarDate")


def _at(*path: str) -> Any:
    return Field(None, validation_alias=AliasPath(*path))


class Summary(Daily):
    steps: Number | None = _at("movement", "steps", "value")
    resting_hr: Number | None = _at("heartRate", "restingValue")
    stress_avg: Number | None = _at("stress", "avgLevel")
    body_battery_high: Number | None = _at("bodyBattery", "maxValue")


class Sleep(Daily):
    sleep_s: Number | None = _at("sleepTimeSeconds")
    sleep_score: Number | None = _at("sleepScores", "overall", "value")


class Hrv(Daily):
    hrv: Number | None = _at("lastNightAvg")
    hrv_low: Number | None = _at("baseline", "balancedLow")
    hrv_high: Number | None = _at("baseline", "balancedUpper")


class Vo2(Daily):
    day: date = Field(
        validation_alias=AliasChoices(
            AliasPath("generic", "calendarDate"), AliasPath("cycling", "calendarDate")
        )
    )
    vo2_max: Number | None = _at("generic", "vo2MaxPreciseValue")


DAILY_KINDS: dict[str, type[Daily]] = {"summary": Summary, "sleep": Sleep, "hrv": Hrv, "vo2": Vo2}
