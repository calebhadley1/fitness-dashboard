"""Fetches training and health records from Garmin."""

import time
from collections.abc import Callable
from datetime import date
from typing import Any

from garmin_personal_api import GarminPersonalApiClient, HttpError
from pydantic import ValidationError

from fitness_dashboard.garmin.errors import translated_errors
from fitness_dashboard.models.records import Activity, DailyRecord, Hrv, Sleep, Summary, Vo2
from fitness_dashboard.models.results import ActivityResult, FetchResult

PAGE = 100


class GarminSource:
    """Every method raises SourceFailed if Garmin cannot be reached or refuses."""

    max_days = 28  # Longer ranges are not documented as supported.

    def __init__(
        self,
        client: GarminPersonalApiClient,
        *,
        pause: float = 0.3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = client
        self._pause = pause
        self._sleep = sleep

    def activities(self, since: date | None) -> ActivityResult:
        """The activities from this day on, or all of them."""
        found: list[Any] = []
        while True:
            page = _records(
                self._call(
                    self._client.search_activities, start=len(found), limit=PAGE, start_date=since
                )
            )
            found += page
            if len(page) < PAGE:
                break
        result = _read(Activity, found)
        ids = [raw.get("activityId") for raw in found if isinstance(raw, dict)]
        listed = {a.id for a in result.records} | {id for id in ids if isinstance(id, int)}
        return ActivityResult(Activity, result.records, result.rejected, frozenset(listed))

    def has_activity(self, activity_id: int) -> bool:
        def exists() -> bool:
            try:
                self._client.get_activity(activity_id)
            except HttpError as e:
                if e.status_code == 404:
                    return False
                raise
            return True

        return self._call(exists)

    def daily(self, start: date, end: date) -> list[FetchResult[DailyRecord]]:
        """Every kind of daily record for these days, at most `max_days` of them."""
        client = self._client
        summaries = self._call(client.get_daily_summaries, start, end)
        nights = self._call(client.get_daily_sleep_summaries, start, end)
        hrv = self._call(client.get_daily_hrv_summaries, start, end)
        vo2 = self._call(client.get_daily_vo2_max, start, end)
        return [
            _read(Summary, _records(summaries, "data")),
            _read(Sleep, _slept(_records(nights))),
            _read(Hrv, _records(hrv, "hrvSummaries")),
            _read(Vo2, _records(vo2)),
        ]

    def _call[R](self, request: Callable[..., R], *args: Any, **kwargs: Any) -> R:
        """Make one request, then pause to stay clear of Garmin's rate limits."""
        with translated_errors():
            answer = request(*args, **kwargs)
        self._sleep(self._pause)
        return answer


def _read[T: Activity | DailyRecord](model: type[T], raws: list[Any]) -> FetchResult[T]:
    """Read what can be read, and count the records that cannot be used at all."""
    records: list[T] = []
    for raw in raws:
        try:
            records.append(model.read(raw))
        except ValidationError:
            continue
    return FetchResult(model, records, len(raws) - len(records))


def _records(answer: Any, key: str | None = None) -> list[Any]:
    """The list in an answer. An unexpected shape becomes one record, which fails its check."""
    if answer is None:
        return []
    if key:
        answer = answer.get(key) if isinstance(answer, dict) else None
    return answer if isinstance(answer, list) else [answer]


def _slept(nights: list[Any]) -> list[Any]:
    """Leave out Garmin's placeholders for nights without sleep, whose date is null."""
    return [n for n in nights if not (isinstance(n, dict) and n.get("calendarDate", "") is None)]
