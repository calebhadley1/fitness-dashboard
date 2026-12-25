"""Copies new Garmin data into the database."""

import logging
import time
from collections import Counter
from collections.abc import Callable, Iterator
from datetime import date, timedelta
from typing import Any, Protocol

from pydantic import ValidationError

from fitness_dashboard.garmin import GarminError
from fitness_dashboard.records import DAILY_KINDS, Activity, Daily, Record
from fitness_dashboard.storage import Storage

log = logging.getLogger(__name__)

PAGE = 100
CHUNK_DAYS = 28  # Longer ranges are not documented as supported.
FIRST_SYNC_DAYS = 365
OVERLAP_DAYS = 14  # Picks up late watch uploads, edits and deletions.
MAX_DELETION_CHECKS = 10  # More missing at once is more likely an incomplete answer.


class SyncError(Exception):
    """Garmin answered, but with nothing the sync could read."""


class Garmin(Protocol):
    """The parts of Garmin's client that the sync uses."""

    def search_activities(self, *, start: int, limit: int, start_date: Any) -> Any: ...
    def has_activity(self, activity_id: int) -> bool: ...
    def get_daily_summaries(self, start_date: Any, end_date: Any) -> Any: ...
    def get_daily_sleep_summaries(self, start_date: Any, end_date: Any) -> Any: ...
    def get_daily_hrv_summaries(self, start_date: Any, end_date: Any) -> Any: ...
    def get_daily_vo2_max(self, start_date: Any, end_date: Any) -> Any: ...


class Sync:
    def __init__(
        self,
        garmin: Garmin,
        storage: Storage,
        *,
        pause: float = 0.3,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._garmin = garmin
        self._storage = storage
        self._pause = pause
        self._sleep = sleep
        self._usable: Counter[str] = Counter()
        self._skipped: Counter[str] = Counter()

    def run(self, today: date, since: date | None = None) -> int:
        """Fetch what is new, and older data back to `since`. Returns how many records it skipped.

        Raises SyncError, after saving the rest, if a whole kind of record was unusable.
        """
        self._usable.clear()
        self._skipped.clear()
        missing = self._activities(today, since)
        self._daily(today, since)
        # Last, so that a problem here cannot hold up new data.
        self._remove_deleted(missing)
        if broken := [kind for kind in self._skipped if not self._usable[kind]]:
            raise SyncError(f"Could not read any {', '.join(broken)} record. Did Garmin change it?")
        return self._skipped.total()

    def _activities(self, today: date, since: date | None) -> set[int]:
        """Save activities, and return the stored ones that Garmin left out."""
        # With no history yet, start stays None, which fetches all of it.
        start = _resume_from(self._storage.last_activity_day(), today)
        if start and since:
            start = min(start, since)
        found: list[Any] = []
        while True:
            page = _records(
                self._garmin.search_activities(start=len(found), limit=PAGE, start_date=start)
            )
            self._sleep(self._pause)
            found += page
            if len(page) < PAGE:
                break
        self._storage.save_activities(self._read("activity", Activity, found))
        log.info("Activities: %d fetched", len(found))
        if not start:
            return set()
        listed = {r.get("activityId") for r in found if isinstance(r, dict)}
        return {id for id in self._storage.activity_ids_since(start) if id not in listed}

    def _remove_deleted(self, missing: set[int]) -> None:
        """Drop stored activities that Garmin confirms are gone, not merely left out."""
        if len(missing) > MAX_DELETION_CHECKS:
            log.warning("Garmin left out %d stored activities. Keeping them.", len(missing))
            return
        for activity_id in missing:
            try:
                if not self._garmin.has_activity(activity_id):
                    self._storage.delete_activity(activity_id)
                    log.info("Removed an activity that was deleted on Garmin")
            except GarminError as e:
                log.warning("Kept an activity that Garmin left out. Checking it failed: %s", e)
            self._sleep(self._pause)

    def _daily(self, today: date, since: date | None) -> None:
        resume = _resume_from(self._storage.last_daily_day(), today)
        start = resume or today - timedelta(FIRST_SYNC_DAYS)
        # New days go oldest first and older ones newest first. Stored days then never have a
        # hole, so an interrupted sync can resume from the last one.
        for first, last in _chunks(start, today):
            self._save_days(first, last)
        if since and since < start:
            for first, last in reversed(list(_chunks(since, start - timedelta(1)))):
                self._save_days(first, last)

    def _save_days(self, start: date, end: date) -> None:
        g = self._garmin
        answers = {
            "summary": lambda: _records(g.get_daily_summaries(start, end), "data"),
            "sleep": lambda: _slept(_records(g.get_daily_sleep_summaries(start, end))),
            "hrv": lambda: _records(g.get_daily_hrv_summaries(start, end), "hrvSummaries"),
            "vo2": lambda: _records(g.get_daily_vo2_max(start, end)),
        }
        records: list[Daily] = []
        for kind, fetch in answers.items():
            records += self._read(kind, DAILY_KINDS[kind], fetch())
            self._sleep(self._pause)
        # Together, so that a stored day always has every kind.
        self._storage.save_daily(records)
        log.info("Daily health %s to %s: %d records", start, end, len(records))

    def _read[T: Record](self, kind: str, model: type[T], raws: list[Any]) -> list[T]:
        """Check the records. Unusable ones are logged, counted and left out."""
        usable: list[T] = []
        for raw in raws:
            try:
                usable.append(model.read(raw))
            except ValidationError:
                pass
        if skipped := len(raws) - len(usable):
            log.warning("Skipped %d malformed %s records", skipped, kind)
            self._skipped[kind] += skipped
        self._usable[kind] += len(usable)
        return usable


def _resume_from(last: date | None, today: date) -> date | None:
    # A watch with a wrong clock can date an activity in the future.
    return min(last, today) - timedelta(OVERLAP_DAYS) if last else None


def _chunks(start: date, end: date) -> Iterator[tuple[date, date]]:
    while start <= end:
        last = min(start + timedelta(CHUNK_DAYS - 1), end)
        yield start, last
        start = last + timedelta(1)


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
