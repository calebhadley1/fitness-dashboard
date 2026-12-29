"""The Garmin records we store: the values we use, and where Garmin puts each one.

Garmin's client returns plain JSON without types, so the ones we rely on are declared here.
"""

from collections.abc import Mapping
from datetime import date, datetime, time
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
    model_validator,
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


# Far above any real value. Much larger ones overflow when a duration is added to a date.
LIMIT = 1e9
Finite = Annotated[float, Field(allow_inf_nan=False, ge=-LIMIT, le=LIMIT)]
Number = Annotated[Finite | None, WrapValidator(_none_if_odd)]
Amount = Annotated[Annotated[Finite, Field(ge=0)] | None, WrapValidator(_none_if_odd)]
# Before any real record. A sync looks back from the last stored day, which fails in the year 1.
EARLIEST = date(1970, 1, 1)
Text = Annotated[str | None, WrapValidator(_none_if_odd)]


def _in_odd_group(raw: Any, alias: Any) -> bool:
    """Whether a group on the way to this value is neither an object nor null.

    pydantic takes the value for missing then.
    """
    if isinstance(alias, AliasPath):
        for key in alias.path[:-1]:
            raw = raw.get(key)
            if not isinstance(raw, dict):
                return raw is not None
    return False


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
        for name in cls.optional_values():
            if _in_odd_group(raw, cls.model_fields[name].validation_alias):
                odd.add(name)
        # Naming the odd values here also marks them as mentioned.
        update = {**dict.fromkeys(odd), "raw": raw, "unreadable": frozenset(odd)}
        return record.model_copy(update=update)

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
    started_at: NaiveDatetime = Field(  # Local time.
        ge=datetime.combine(EARLIEST, time()), validation_alias="startTimeLocal"
    )
    type: str = Field(validation_alias=AliasPath("activityType", "typeKey"))
    name: Text = Field(None, validation_alias="activityName")
    duration_s: Amount = Field(None, validation_alias="duration")
    distance_m: Amount = Field(None, validation_alias="distance")
    avg_hr: Number = Field(None, validation_alias="averageHR")
    avg_power: Number = Field(None, validation_alias="avgPower")
    training_load: Number = Field(None, validation_alias="activityTrainingLoad")

    @property
    def day(self) -> date:
        return self.started_at.date()


class DailyRecord(Record):
    """One kind of daily health record."""

    day: date = Field(ge=EARLIEST, validation_alias="calendarDate")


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
        ge=EARLIEST,
        validation_alias=AliasChoices(
            AliasPath("generic", "calendarDate"), AliasPath("cycling", "calendarDate")
        ),
    )
    vo2_max: Number = Field(None, validation_alias=AliasPath("generic", "vo2MaxPreciseValue"))

    @model_validator(mode="before")
    @classmethod
    def _check_running_part(cls, raw: Any, info: ValidationInfo) -> Any:
        running = raw.get("generic") if isinstance(raw, dict) else None
        if not isinstance(running, dict):
            return raw
        if running.get("calendarDate") is None:
            # Without the null, the cycling date counts.
            return {**raw, "generic": {k: v for k, v in running.items() if k != "calendarDate"}}
        if "vo2MaxPreciseValue" not in running and info.context is not None:
            info.context.add("vo2_max")  # A dated running part has always had it.
        return raw


DAILY_KINDS: tuple[type[DailyRecord], ...] = (Summary, Sleep, Hrv, Vo2)
