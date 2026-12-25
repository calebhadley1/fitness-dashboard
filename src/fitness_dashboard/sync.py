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
ENOUGH_TO_EXPECT = 5  # A value can be missing from a few records without anything being wrong.
BEGINNING = date.min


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
        self._start_over()

    def _start_over(self) -> None:
        self._read_count: Counter[type[Record]] = Counter()
        self._unread_count: Counter[type[Record]] = Counter()
        self._absent_count: Counter[tuple[type[Record], str]] = Counter()
        self._retry: dict[str, date] = {}  # The first day to fetch again, by kind.

    def run(self, today: date, since: date | None = None) -> list[str]:
        """Fetch what is new, and older data back to `since`. Returns problems to show the user."""
        self._start_over()
        missing = self._activities(today, since)
        self._daily(today, since)
        # Last, so that a problem here cannot hold up new data.
        self._remove_deleted(missing)
        # This sync covered everything that earlier ones could not read.
        self._storage.replace_unread(self._retry)
        problems = self._problems()
        for problem in problems:
            log.warning(problem)
        return problems

    def _problems(self) -> list[str]:
        problems = []
        for model, count in self._unread_count.items():
            records = "record" if count == 1 else "records"
            problems.append(
                f"Could not fully read {count} {model.label} {records}. The next sync tries again."
            )
        for (model, column), count in self._absent_count.items():
            if count == self._read_count[model] >= ENOUGH_TO_EXPECT:
                problems.append(
                    f"None of the {count} {model.label} records has a {model.expected[column]}. "
                    "Either it was not measured, or Garmin changed its format."
                )
        return problems

    def _activities(self, today: date, since: date | None) -> set[int]:
        """Save activities, and return the stored ones that Garmin left out."""
        # With no history yet, fetch all of it.
        start = _resume_from(self._storage.last_activity_day(), today) or BEGINNING
        start = min(start, since or start, self._storage.unread_since(["activity"]) or start)
        found: list[Any] = []
        while True:
            page = _records(
                self._garmin.search_activities(
                    start=len(found), limit=PAGE, start_date=None if start == BEGINNING else start
                )
            )
            self._sleep(self._pause)
            found += page
            if len(page) < PAGE:
                break
        activities = self._read("activity", Activity, found, start)
        self._storage.save_activities(activities)
        log.info("Activities: %d fetched", len(found))
        listed = {a.id for a in activities}
        # An activity we cannot read is still there.
        ids = [r.get("activityId") for r in found if isinstance(r, dict)]
        listed |= {id for id in ids if isinstance(id, int)}
        return self._storage.activity_ids_since(start) - listed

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
        start = min(start, self._storage.unread_since(DAILY_KINDS) or start)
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
            records += self._read(kind, DAILY_KINDS[kind], fetch(), start)
            self._sleep(self._pause)
        # Together, so that a stored day always has every kind.
        self._storage.save_daily(records)
        log.info("Daily health %s to %s: %d records", start, end, len(records))

    def _read[T: Activity | Daily](
        self, kind: str, model: type[T], raws: list[Any], start: date
    ) -> list[T]:
        """Check the records of the days from `start`. Leaves out those it cannot use at all."""
        usable: list[T] = []
        retry: list[date] = []
        for raw in raws:
            try:
                record = model.read(raw)
            except ValidationError:
                retry.append(start)  # Its own day may be what is wrong.
                continue
            usable.append(record)
            if record.unread:
                retry.append(max(record.day, start))
            self._absent_count.update((model, name) for name in record.absent & set(model.expected))
        self._read_count[model] += len(usable)
        if retry:
            self._unread_count[model] += len(retry)
            self._retry[kind] = min(*retry, self._retry.get(kind, retry[0]))
            # Saved before the records are, in case the sync is interrupted.
            self._storage.add_unread(kind, self._retry[kind])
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
