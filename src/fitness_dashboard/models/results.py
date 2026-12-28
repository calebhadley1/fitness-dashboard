"""What a source returns, and what a sync did with it."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from typing import NamedTuple, Self

from fitness_dashboard.models.records import Activity, DailyRecord

ENOUGH_TO_EXPECT = 5  # A value can be missing from a few records without anything being wrong.


@dataclass(frozen=True)
class FetchResult[T: Activity | DailyRecord]:
    """The records of one kind from one stretch of days."""

    model: type[T]
    records: Sequence[T]
    rejected: int  # Records that could not be used at all.

    @property
    def seen(self) -> frozenset[str]:
        """Values that at least one record mentioned, even to say it has none."""
        return frozenset().union(*(record.model_fields_set for record in self.records))


@dataclass(frozen=True)
class ActivityResult(FetchResult[Activity]):
    # Includes activities that could not be read, so they are not mistaken for deleted ones.
    listed_ids: frozenset[int]


@dataclass(frozen=True)
class KindReport:
    """How well one kind of record could be read. Add two up to cover both stretches of days."""

    model: type[Activity] | type[DailyRecord]
    usable: int
    unreadable: int  # Records that were rejected, or have a value that could not be read.
    seen: frozenset[str]
    retry_from: date | None  # The first day to fetch again.

    @classmethod
    def of(cls, result: FetchResult[Activity | DailyRecord], start: date) -> Self:
        """Report on a result that covers the days from `start`."""
        damaged = [record.day for record in result.records if record.unreadable]
        # A rejected record could be from any of the days, and a damaged one can be misdated.
        retry = [start] * bool(result.rejected) + [max(day, start) for day in damaged]
        return cls(
            model=result.model,
            usable=len(result.records),
            unreadable=result.rejected + len(damaged),
            seen=result.seen,
            retry_from=min(retry, default=None),
        )

    def __add__(self, other: Self) -> Self:
        days = [day for day in (self.retry_from, other.retry_from) if day]
        return type(self)(
            model=self.model,
            usable=self.usable + other.usable,
            unreadable=self.unreadable + other.unreadable,
            seen=self.seen | other.seen,
            retry_from=min(days, default=None),
        )

    @property
    def problems(self) -> list[str]:
        """What to tell the user."""
        problems = []
        if self.unreadable:
            records = "record" if self.unreadable == 1 else "records"
            problems.append(
                f"Could not fully read {self.unreadable} {self.model.label} {records}. "
                "The next sync tries again."
            )
        if self.usable >= ENOUGH_TO_EXPECT:
            problems += [
                f"None of the {self.usable} {self.model.label} records has a {label}. "
                "Either it was not measured, or Garmin changed its format."
                for name, label in self.model.expected.items()
                if name not in self.seen
            ]
        return problems


@dataclass(frozen=True)
class SyncReport:
    """What happened in one full sync."""

    activities: KindReport
    daily: Sequence[KindReport]

    @property
    def problems(self) -> list[str]:
        return [problem for kind in (self.activities, *self.daily) for problem in kind.problems]


class LastSync(NamedTuple):
    """The last sync that finished."""

    finished_at: datetime
    problems: list[str]
