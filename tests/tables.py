"""Tables of made-up data, from the real database code. So they have the columns the app gets."""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from fitness_dashboard.store.frames import Activities, Daily, Frame
from fitness_dashboard.store.records import Activity, DailyRecord
from fitness_dashboard.store.storage import Storage


def activities(*rows: Iterable[Any]) -> Frame[Activities]:
    """From rows of a start, Garmin's type, seconds, meters and load. The last two are optional.

    A dictionary at the end holds further values of Garmin's record.
    """
    with Storage(":memory:") as storage:
        storage.save_activities(_activity(id, *row) for id, row in enumerate(rows, start=1))
        return storage.activities()


def _activity(
    id: int,
    started_at: str,
    type: str,
    duration_s: float | None,
    distance_m: float | None = None,
    training_load: float | None = None,
    raw: dict[str, Any] | None = None,
) -> Activity:
    return Activity(
        id=id,
        started_at=datetime.fromisoformat(started_at),
        type=type,
        name="Made-up",
        duration_s=duration_s,
        distance_m=distance_m,
        avg_hr=None,
        avg_power=None,
        training_load=training_load,
        raw=raw or {},
    )


def daily(records: Iterable[DailyRecord]) -> Frame[Daily]:
    with Storage(":memory:") as storage:
        storage.save_daily(records)
        return storage.daily()
