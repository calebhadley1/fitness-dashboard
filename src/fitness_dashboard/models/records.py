"""The Garmin records we store: the values we use, and where Garmin puts each one.

Garmin's client returns plain JSON without types, so the ones we rely on are declared here.
"""

from collections.abc import Mapping
from datetime import date
from typing import Annotated, Any, ClassVar, Self

from pydantic import (
    AliasChoices,
    AliasPath,
    BaseModel,
    ConfigDict,
    Field,
    NaiveDatetime,
    ValidationError,
    ValidationInfo,
    ValidatorFunctionWrapHandler,
    WrapValidator,
)


def _none_if_odd(value: Any, check: ValidatorFunctionWrapHandler, info: ValidationInfo) -> Any:
    """Give up a value we cannot read, but not its record. `Record.read` collects the names."""
    try:
        return check(value)
    except ValidationError:
        if info.context is None:
            raise
        info.context.add(info.field_name)
        return None


Number = Annotated[Annotated[float, Field(allow_inf_nan=False)] | None, WrapValidator(_none_if_odd)]
Text = Annotated[str | None, WrapValidator(_none_if_odd)]


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, validate_by_name=True, validate_by_alias=True)

    kind: ClassVar[str]
    label: ClassVar[str]
    # Values that some record in any two weeks should have, and what to call them.
    expected: ClassVar[Mapping[str, str]] = {}

    raw: dict[str, Any] = Field(default={}, repr=False)
    # Values that Garmin sent in a form we cannot read. They are None here.
    unreadable: frozenset[str] = frozenset()

    @classmethod
    def read(cls, raw: Any) -> Self:
        """Read Garmin's record. Raises ValidationError if a value we cannot do without is odd."""
        odd: set[str] = set()
        record = cls.model_validate(raw, context=odd, by_alias=True, by_name=False)
        return record.model_copy(update={"raw": raw, "unreadable": frozenset(odd)})

    @classmethod
    def optional_values(cls) -> list[str]:
        """The values that a usable record may lack."""
        fields = cls.model_fields.items()
        return [n for n, f in fields if not f.is_required() and n not in Record.model_fields]


class Activity(Record):
    kind = "activity"
    label = "activity"
    expected = {"duration_s": "duration", "training_load": "training load"}

    id: int = Field(gt=0, lt=2**63, validation_alias="activityId")
    started_at: NaiveDatetime = Field(validation_alias="startTimeLocal")  # Local time.
    type: str = Field(validation_alias=AliasPath("activityType", "typeKey"))
    name: Text = Field(None, validation_alias="activityName")
    duration_s: Number = Field(None, validation_alias="duration")
    distance_m: Number = Field(None, validation_alias="distance")
    avg_hr: Number = Field(None, validation_alias="averageHR")
    avg_power: Number = Field(None, validation_alias="avgPower")
    training_load: Number = Field(None, validation_alias="activityTrainingLoad")

    @property
    def day(self) -> date:
        return self.started_at.date()


class DailyRecord(Record):
    """One kind of daily health record."""

    day: date = Field(validation_alias="calendarDate")


class Summary(DailyRecord):
    kind = "summary"
    label = "daily summary"
    expected = {"resting_hr": "resting heart rate"}

    steps: Number = Field(None, validation_alias=AliasPath("movement", "steps", "value"))
    resting_hr: Number = Field(None, validation_alias=AliasPath("heartRate", "restingValue"))
    stress_avg: Number = Field(None, validation_alias=AliasPath("stress", "avgLevel"))
    body_battery_high: Number = Field(None, validation_alias=AliasPath("bodyBattery", "maxValue"))


class Sleep(DailyRecord):
    kind = "sleep"
    label = "sleep"
    expected = {"sleep_s": "sleep time"}

    sleep_s: Number = Field(None, validation_alias="sleepTimeSeconds")
    sleep_score: Number = Field(None, validation_alias=AliasPath("sleepScores", "overall", "value"))


class Hrv(DailyRecord):
    kind = "hrv"
    label = "HRV"
    expected = {"hrv": "nightly average", "hrv_low": "usual low", "hrv_high": "usual high"}

    hrv: Number = Field(None, validation_alias="lastNightAvg")
    hrv_low: Number = Field(None, validation_alias=AliasPath("baseline", "balancedLow"))
    hrv_high: Number = Field(None, validation_alias=AliasPath("baseline", "balancedUpper"))


class Vo2(DailyRecord):
    kind = "vo2"
    label = "VO2 max"

    # Garmin has one part for running and one for cycling, and leaves out the other.
    day: date = Field(
        validation_alias=AliasChoices(
            AliasPath("generic", "calendarDate"), AliasPath("cycling", "calendarDate")
        )
    )
    vo2_max: Number = Field(None, validation_alias=AliasPath("generic", "vo2MaxPreciseValue"))


DAILY_KINDS: tuple[type[DailyRecord], ...] = (Summary, Sleep, Hrv, Vo2)
