"""Copies new records from Garmin into the database."""

import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import reduce
from operator import add

from fitness_dashboard.failures import SourceFailed
from fitness_dashboard.garmin import GarminSource
from fitness_dashboard.store.records import DAILY_KINDS, Activity
from fitness_dashboard.store.results import KindReport
from fitness_dashboard.store.storage import Storage

log = logging.getLogger(__name__)

FIRST_SYNC_DAYS = 365
OVERLAP_DAYS = 14  # Picks up late watch uploads, edits and deletions.
MAX_DELETION_CHECKS = 10  # More missing at once is more likely an incomplete answer.
BEGINNING = date.min


@dataclass(frozen=True)
class SyncReport:
    """What happened in one full sync."""

    activities: KindReport
    daily: Sequence[KindReport]

    @property
    def problems(self) -> list[str]:
        return [problem for kind in (self.activities, *self.daily) for problem in kind.problems]


class ActivitySync:
    """Keeps the stored activities the same as Garmin's."""

    def __init__(self, source: GarminSource, storage: Storage) -> None:
        self._source = source
        self._storage = storage

    def run(self, today: date, since: date | None = None) -> KindReport:
        """Fetch what is new, and look for changes back to `since`. The first run fetches all."""
        start = _resume_from(self._storage.last_activity_day(), today) or BEGINNING
        start = min(start, since or start, self._storage.unread_since([Activity.kind]) or start)
        result = self._source.activities(None if start == BEGINNING else start)
        report = KindReport.of(result, start)
        # Before saving, in case the sync is interrupted.
        self._storage.add_unread([report])
        self._storage.save_activities(result.records)
        log.info("Activities: %d fetched", len(result.records) + result.rejected)
        self._remove_deleted(self._storage.activity_ids_since(start) - result.listed_ids)
        self._storage.replace_unread([report])
        return report

    def _remove_deleted(self, missing: set[int]) -> None:
        """Drop stored activities that Garmin confirms are gone, not merely left out."""
        if len(missing) > MAX_DELETION_CHECKS:
            log.warning("Garmin left out %d stored activities. Keeping them.", len(missing))
            return
        for activity_id in missing:
            try:
                if not self._source.has_activity(activity_id):
                    self._storage.delete_activity(activity_id)
                    log.info("Removed an activity that was deleted on Garmin")
            except SourceFailed as e:
                log.warning("Kept an activity that Garmin left out. Checking it failed: %s", e)


class DailySync:
    """Keeps the stored days of health data complete, without holes."""

    def __init__(self, source: GarminSource, storage: Storage) -> None:
        self._source = source
        self._storage = storage

    def run(self, today: date, since: date | None = None) -> list[KindReport]:
        """Fetch what is new, and older days back to `since`. Reports on each kind of record."""
        resume = _resume_from(self._storage.last_daily_day(), today)
        start = resume or today - timedelta(FIRST_SYNC_DAYS)
        start = min(start, self._storage.unread_since(k.kind for k in DAILY_KINDS) or start)
        # New days go oldest first and older ones newest first. Stored days then never have a
        # hole, so an interrupted sync can resume from the last one.
        stretches = list(self._stretches(start, today))
        if since:
            stretches += reversed(list(self._stretches(since, start - timedelta(1))))
        reports = [self._save(first, last) for first, last in stretches]
        totals = [reduce(add, kind) for kind in zip(*reports, strict=True)]
        self._storage.replace_unread(totals)
        return totals

    def _save(self, start: date, end: date) -> list[KindReport]:
        results = self._source.daily(start, end)
        reports = [KindReport.of(result, start) for result in results]
        # Before saving, in case the sync is interrupted.
        self._storage.add_unread(reports)
        records = [record for result in results for record in result.records]
        # Together, so that a stored day always has every kind.
        self._storage.save_daily(records)
        log.info("Daily health %s to %s: %d records", start, end, len(records))
        return reports

    def _stretches(self, start: date, end: date) -> Iterator[tuple[date, date]]:
        """Split the days into stretches that the source can return at once."""
        while start <= end:
            last = min(start + timedelta(self._source.max_days - 1), end)
            yield start, last
            start = last + timedelta(1)


def _resume_from(last: date | None, today: date) -> date | None:
    # A watch with a wrong clock can date an activity in the future.
    return min(last, today) - timedelta(OVERLAP_DAYS) if last else None
