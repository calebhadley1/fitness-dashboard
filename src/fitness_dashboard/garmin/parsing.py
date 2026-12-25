"""Turns Garmin's records into ours."""

from collections.abc import Mapping
from typing import Any

from pydantic import ValidationError

from fitness_dashboard.models.records import (
    Activity,
    DailyRecord,
    Hrv,
    Record,
    Sleep,
    Summary,
    Vo2,
)
from fitness_dashboard.models.results import FetchResult

# Where Garmin puts each value. When there are several places, the first with a value counts.
PATHS: Mapping[type[Record], Mapping[str, tuple[str, ...]]] = {
    Activity: {
        "id": ("activityId",),
        "started_at": ("startTimeLocal",),
        "type": ("activityType.typeKey",),
        "name": ("activityName",),
        "duration_s": ("duration",),
        "distance_m": ("distance",),
        "avg_hr": ("averageHR",),
        "avg_power": ("avgPower",),
        "training_load": ("activityTrainingLoad",),
    },
    Summary: {
        "day": ("calendarDate",),
        "steps": ("movement.steps.value",),
        "resting_hr": ("heartRate.restingValue",),
        "stress_avg": ("stress.avgLevel",),
        "body_battery_high": ("bodyBattery.maxValue",),
    },
    Sleep: {
        "day": ("calendarDate",),
        "sleep_s": ("sleepTimeSeconds",),
        "sleep_score": ("sleepScores.overall.value",),
    },
    Hrv: {
        "day": ("calendarDate",),
        "hrv": ("lastNightAvg",),
        "hrv_low": ("baseline.balancedLow",),
        "hrv_high": ("baseline.balancedUpper",),
    },
    Vo2: {
        "day": ("generic.calendarDate", "cycling.calendarDate"),
        "vo2_max": ("generic.vo2MaxPreciseValue",),
    },
}


class _Unreadable(Exception):
    """The record, or the value, is not in a form we know."""


def parse_all[T: Activity | DailyRecord](model: type[T], raws: list[Any]) -> FetchResult[T]:
    """Read what can be read, and count the records that cannot be used at all."""
    records: list[T] = []
    seen: set[str] = set()
    for raw in raws:
        try:
            record, mentioned = _parse(model, raw)
        except _Unreadable:
            continue
        records.append(record)
        seen |= mentioned
    return FetchResult(model, records, len(raws) - len(records), frozenset(seen))


def _parse[T: Record](model: type[T], raw: Any) -> tuple[T, set[str]]:
    """The record, and the names of the values that Garmin mentioned."""
    if not isinstance(raw, dict):
        raise _Unreadable
    values: dict[str, Any] = {}
    mentioned: set[str] = set()
    unreadable: set[str] = set()
    for name, paths in PATHS[model].items():
        for path in paths:
            try:
                value = _look_up(raw, path)
            except KeyError:
                continue
            except _Unreadable:
                unreadable.add(name)
                value = None
            mentioned.add(name)
            if value is not None:
                values[name] = value
                break
    optional = set(model.optional_values())
    try:
        record = model(**values, raw=raw, unreadable=frozenset(unreadable & optional))
    except ValidationError as e:
        # Give up odd values one by one, but not the record, unless it cannot do without them.
        odd = {str(error["loc"][0]) for error in e.errors()}
        if not odd <= optional:
            raise _Unreadable from e
        kept = {name: value for name, value in values.items() if name not in odd}
        record = model(**kept, raw=raw, unreadable=frozenset((unreadable & optional) | odd))
    return record, mentioned


def _look_up(raw: dict[str, Any], path: str) -> Any:
    """The value, or None where Garmin says there is none. Raises KeyError if it is left out."""
    value: Any = raw
    for key in path.split("."):
        if value is None:
            return None
        if not isinstance(value, dict):
            raise _Unreadable
        value = value[key]
    return value
