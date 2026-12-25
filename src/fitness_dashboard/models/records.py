"""What the dashboard stores about training and health, whatever source it came from."""

from collections.abc import Mapping
from datetime import date
from typing import Annotated, Any, ClassVar

from pydantic import BaseModel, ConfigDict, Field, NaiveDatetime

Number = Annotated[float, Field(allow_inf_nan=False)] | None


class Record(BaseModel):
    model_config = ConfigDict(frozen=True)

    kind: ClassVar[str]
    label: ClassVar[str]
    # Values that some record in any two weeks should have, and what to call them.
    expected: ClassVar[Mapping[str, str]] = {}

    raw: dict[str, Any] = Field(repr=False)
    # Values that the source sent in a form we cannot read. They are None here.
    unreadable: frozenset[str] = frozenset()

    @classmethod
    def optional_values(cls) -> list[str]:
        """The values that a usable record may lack."""
        fields = cls.model_fields.items()
        return [name for name, f in fields if not f.is_required() and name != "unreadable"]


class Activity(Record):
    kind = "activity"
    label = "activity"
    expected = {"duration_s": "duration", "training_load": "training load"}

    id: Annotated[int, Field(gt=0, lt=2**63)]
    started_at: NaiveDatetime  # Local time.
    type: str
    name: str | None = None
    duration_s: Number = None
    distance_m: Number = None
    avg_hr: Number = None
    avg_power: Number = None
    training_load: Number = None

    @property
    def day(self) -> date:
        return self.started_at.date()


class DailyRecord(Record):
    """One kind of daily health record."""

    day: date


class Summary(DailyRecord):
    kind = "summary"
    label = "daily summary"
    expected = {"resting_hr": "resting heart rate"}

    steps: Number = None
    resting_hr: Number = None
    stress_avg: Number = None
    body_battery_high: Number = None


class Sleep(DailyRecord):
    kind = "sleep"
    label = "sleep"
    expected = {"sleep_s": "sleep time"}

    sleep_s: Number = None
    sleep_score: Number = None


class Hrv(DailyRecord):
    kind = "hrv"
    label = "HRV"
    expected = {"hrv": "nightly average", "hrv_low": "usual low", "hrv_high": "usual high"}

    hrv: Number = None
    hrv_low: Number = None
    hrv_high: Number = None


class Vo2(DailyRecord):
    kind = "vo2"
    label = "VO2 max"
    expected = {"vo2_max": "running value"}

    vo2_max: Number = None


DAILY_KINDS: tuple[type[DailyRecord], ...] = (Summary, Sleep, Hrv, Vo2)
