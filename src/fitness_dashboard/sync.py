"""Copies new Garmin data into the database."""

import logging
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any, Protocol

from fitness_dashboard.storage import Storage

log = logging.getLogger(__name__)

PAGE = 100
CHUNK_DAYS = 28  # Longer ranges are not documented as supported.
FIRST_SYNC_DAYS = 365
OVERLAP_DAYS = 14  # Picks up late watch uploads, edits and deletions.
MAX_DELETION_CHECKS = 10  # More missing at once is more likely an incomplete answer.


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

    def run(self, today: date, since: date | None = None) -> None:
        """Fetch what is new, or everything from `since`."""
        self._activities(since)
        self._daily(today, since)

    def _activities(self, since: date | None) -> None:
        last = self._storage.last_activity_day()
        # With no history yet, start stays None, which fetches all of it.
        start = since if since and last else last and last - timedelta(OVERLAP_DAYS)
        found: list[dict[str, Any]] = []
        while True:
            page = self._garmin.search_activities(start=len(found), limit=PAGE, start_date=start)
            self._sleep(self._pause)
            found += page or []
            if len(page or []) < PAGE:
                break
        self._storage.save_activities(found)
        log.info("Activities: %d fetched", len(found))
        if start:
            listed = {r.get("activityId") for r in found if isinstance(r, dict)}
            self._remove_deleted(self._storage.activity_ids_since(start) - listed)

    def _remove_deleted(self, missing: set[int]) -> None:
        """Drop stored activities that Garmin confirms are gone, not merely left out."""
        if len(missing) > MAX_DELETION_CHECKS:
            log.warning("Garmin left out %d stored activities. Keeping them.", len(missing))
            return
        for activity_id in missing:
            if not self._garmin.has_activity(activity_id):
                self._storage.delete_activity(activity_id)
                log.info("Removed an activity that was deleted on Garmin")
            self._sleep(self._pause)

    def _daily(self, today: date, since: date | None) -> None:
        last = self._storage.last_daily_day()
        start = since or (
            last - timedelta(OVERLAP_DAYS) if last else today - timedelta(FIRST_SYNC_DAYS)
        )
        # Oldest first, saved as it goes, so an interrupted sync resumes where it stopped.
        while start <= today:
            end = min(start + timedelta(CHUNK_DAYS - 1), today)
            days = self._fetch_days(start, end)
            self._storage.save_daily(days)
            log.info("Daily health %s to %s: %d days", start, end, len(days))
            start = end + timedelta(1)

    def _fetch_days(self, start: date, end: date) -> dict[date, dict[str, dict[str, Any]]]:
        g = self._garmin
        days: dict[date, dict[str, dict[str, Any]]] = defaultdict(dict)

        def add(kind: str, records: list[Any] | None, day_of: Callable[[Any], str | None]) -> None:
            skipped = 0
            for record in records or []:
                try:
                    if day := day_of(record):
                        days[date.fromisoformat(day)][kind] = record
                except (AttributeError, KeyError, TypeError, ValueError):
                    skipped += 1
            if skipped:
                log.warning("Skipped %d malformed %s records", skipped, kind)
            self._sleep(self._pause)

        def calendar_date(record: dict[str, Any]) -> str | None:
            return record["calendarDate"]

        def vo2_date(record: dict[str, Any]) -> str | None:
            return (record.get("generic") or record.get("cycling") or {}).get("calendarDate")

        add("summary", (g.get_daily_summaries(start, end) or {}).get("data"), calendar_date)
        add("sleep", g.get_daily_sleep_summaries(start, end), calendar_date)
        add("hrv", (g.get_daily_hrv_summaries(start, end) or {}).get("hrvSummaries"), calendar_date)
        add("vo2", g.get_daily_vo2_max(start, end), vo2_date)
        return days
