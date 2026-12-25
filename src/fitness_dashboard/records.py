"""Garmin's records, checked as they arrive. Field names on the right are Garmin's."""

from datetime import date
from typing import Annotated, Any, ClassVar, Self

from pydantic import (
    AliasChoices,
    AliasPath,
    BaseModel,
    Field,
    NaiveDatetime,
    PrivateAttr,
    ValidationError,
    ValidationInfo,
    ValidatorFunctionWrapHandler,
    WrapValidator,
)


def _none_if_unreadable(
    value: Any, check: ValidatorFunctionWrapHandler, info: ValidationInfo
) -> Any:
    """Give up one odd value, not the whole record. `Record.read` collects their names."""
    try:
        return check(value)
    except ValidationError:
        if info.context is None:
            raise
        info.context.add(info.field_name)
        return None


Number = Annotated[
    Annotated[float, Field(allow_inf_nan=False)] | None, WrapValidator(_none_if_unreadable)
]
Text = Annotated[str | None, WrapValidator(_none_if_unreadable)]


def _at(*path: str) -> Any:
    """An optional value, and where Garmin puts it."""
    return Field(None, validation_alias=AliasPath(*path))


class Record(BaseModel):
    label: ClassVar[str]
    # Values that some record in any two weeks should have, and what to call them.
    expected: ClassVar[dict[str, str]] = {}

    raw: dict[str, Any] = Field(repr=False)
    _unread: set[str] = PrivateAttr(default_factory=set)
    _absent: set[str] = PrivateAttr(default_factory=set)

    @classmethod
    def read(cls, raw: Any) -> Self:
        """Check one record. Raises pydantic's ValidationError if it cannot be used at all."""
        unread: set[str] = set()
        record = cls.model_validate(
            {**raw, "raw": raw} if isinstance(raw, dict) else raw, context=unread
        )
        for name, field in cls.model_fields.items():
            if field.is_required() or not isinstance(field.validation_alias, AliasPath):
                continue
            value: Any = raw
            for key in field.validation_alias.path:
                if value is None:  # Garmin's way to say there is no value.
                    break
                if not isinstance(value, dict):
                    unread.add(name)
                    break
                if key not in value:
                    record._absent.add(name)
                    break
                value = value[key]
        record._unread = unread
        return record

    @property
    def unread(self) -> set[str]:
        """The values that are there, but not in a form we can read."""
        return self._unread

    @property
    def absent(self) -> set[str]:
        """The values that Garmin left out. Normal for one record, but not for all of them."""
        return self._absent


class Activity(Record):
    label = "activity"
    expected = {"duration_s": "duration", "training_load": "training load"}

    id: Annotated[int, Field(gt=0, lt=2**63, alias="activityId")]
    started_at: NaiveDatetime = Field(alias="startTimeLocal")
    type: str = Field(validation_alias=AliasPath("activityType", "typeKey"))
    name: Text = _at("activityName")
    duration_s: Number = _at("duration")
    distance_m: Number = _at("distance")
    avg_hr: Number = _at("averageHR")
    avg_power: Number = _at("avgPower")
    training_load: Number = _at("activityTrainingLoad")

    @property
    def day(self) -> date:
        return self.started_at.date()


class Daily(Record):
    """One kind of daily record. Its other fields are columns of the daily table."""

    day: date = Field(alias="calendarDate")


class Summary(Daily):
    label = "daily summary"
    expected = {"resting_hr": "resting heart rate"}

    steps: Number = _at("movement", "steps", "value")
    resting_hr: Number = _at("heartRate", "restingValue")
    stress_avg: Number = _at("stress", "avgLevel")
    body_battery_high: Number = _at("bodyBattery", "maxValue")


class Sleep(Daily):
    label = "sleep"
    expected = {"sleep_s": "sleep time"}

    sleep_s: Number = _at("sleepTimeSeconds")
    sleep_score: Number = _at("sleepScores", "overall", "value")


class Hrv(Daily):
    label = "HRV"
    expected = {"hrv": "nightly average", "hrv_low": "usual low", "hrv_high": "usual high"}

    hrv: Number = _at("lastNightAvg")
    hrv_low: Number = _at("baseline", "balancedLow")
    hrv_high: Number = _at("baseline", "balancedUpper")


class Vo2(Daily):
    label = "VO2 max"
    expected = {"vo2_max": "running value"}

    day: date = Field(
        validation_alias=AliasChoices(
            AliasPath("generic", "calendarDate"), AliasPath("cycling", "calendarDate")
        )
    )
    vo2_max: Number = _at("generic", "vo2MaxPreciseValue")


DAILY_KINDS: dict[str, type[Daily]] = {"summary": Summary, "sleep": Sleep, "hrv": Hrv, "vo2": Vo2}
