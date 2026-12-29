"""The SQLite database. All SQL lives here."""

import json
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from fitness_dashboard.sports import sport_of
from fitness_dashboard.store.frames import Activities, Daily, Frame
from fitness_dashboard.store.records import Activity, DailyRecord
from fitness_dashboard.store.results import KindReport, LastSync

SCHEMA = """
CREATE TABLE IF NOT EXISTS activities (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,          -- local time
    type TEXT NOT NULL,                -- Garmin's type key
    name TEXT,
    duration_s REAL,
    distance_m REAL,
    avg_hr REAL,
    avg_power REAL,
    training_load REAL,
    raw TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS activities_started_at ON activities (started_at);
CREATE TABLE IF NOT EXISTS daily (
    day TEXT PRIMARY KEY,
    steps INTEGER,
    resting_hr INTEGER,
    stress_avg INTEGER,
    body_battery_high INTEGER,
    sleep_s INTEGER,
    sleep_score INTEGER,
    hrv INTEGER,
    hrv_low INTEGER,
    hrv_high INTEGER,
    vo2_max REAL
);
CREATE TABLE IF NOT EXISTS daily_raw (
    day TEXT NOT NULL,
    kind TEXT NOT NULL,
    raw TEXT NOT NULL,
    PRIMARY KEY (day, kind)
);
CREATE TABLE IF NOT EXISTS syncs (
    finished_at TEXT NOT NULL,
    problems TEXT NOT NULL             -- a JSON list of sentences for the page
);
CREATE TABLE IF NOT EXISTS unread (    -- what the next sync has to fetch again
    kind TEXT NOT NULL,
    start TEXT NOT NULL
);
"""


class Storage:
    def __init__(self, path: Path | str) -> None:
        if isinstance(path, Path):
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.executescript(SCHEMA)

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> "Storage":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def save_activities(self, activities: Iterable[Activity]) -> None:
        """Add or update activities."""
        with self._db:
            for a in activities:
                values = a.model_dump(exclude={"raw", "unreadable"})
                values["started_at"] = a.started_at.isoformat(sep=" ", timespec="seconds")
                values["raw"] = json.dumps(a.raw)
                # A value we could not read must not blank out what was stored before.
                updates = ", ".join(f"{n} = excluded.{n}" for n in values if n not in a.unreadable)
                self._db.execute(
                    f"INSERT INTO activities ({', '.join(values)}) "
                    f"VALUES ({','.join('?' * len(values))}) "
                    f"ON CONFLICT (id) DO UPDATE SET {updates}",
                    tuple(values.values()),
                )

    def activity_ids_since(self, day: date) -> set[int]:
        rows = self._db.execute("SELECT id FROM activities WHERE started_at >= ?", (str(day),))
        return {id for (id,) in rows}

    def delete_activity(self, activity_id: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM activities WHERE id = ?", (activity_id,))

    def save_daily(self, records: Iterable[DailyRecord]) -> None:
        """Store daily records. Those of the same day share a row."""
        with self._db:
            for record in records:
                values = record.model_dump(exclude={"raw", "unreadable", "day"})
                # A value that is missing this time must not blank out what was stored before.
                updates = ", ".join(f"{n} = coalesce(excluded.{n}, {n})" for n in values)
                self._db.execute(
                    f"INSERT INTO daily (day, {', '.join(values)}) "
                    f"VALUES ({','.join('?' * (len(values) + 1))}) "
                    f"ON CONFLICT (day) DO UPDATE SET {updates}",
                    (str(record.day), *values.values()),
                )
                self._db.execute(
                    "INSERT OR REPLACE INTO daily_raw VALUES (?, ?, ?)",
                    (str(record.day), record.kind, json.dumps(record.raw)),
                )

    def add_unread(self, reports: Iterable[KindReport]) -> None:
        """Remember the days that need another try."""
        with self._db:
            self._add_unread(reports)

    def replace_unread(self, reports: Iterable[KindReport]) -> None:
        """Forget the earlier days of these kinds. A finished sync has tried them all again."""
        reports = list(reports)
        with self._db:
            self._db.executemany(
                "DELETE FROM unread WHERE kind = ?", [(r.model.kind,) for r in reports]
            )
            self._add_unread(reports)

    def _add_unread(self, reports: Iterable[KindReport]) -> None:
        rows = [(r.model.kind, str(r.retry_from)) for r in reports if r.retry_from]
        self._db.executemany("INSERT INTO unread VALUES (?, ?)", rows)

    def unread_since(self, kinds: Iterable[str]) -> date | None:
        """The first day that needs another try, for any of these kinds."""
        rows = self._db.execute("SELECT kind, start FROM unread").fetchall()
        wanted = set(kinds)
        return min((date.fromisoformat(day) for kind, day in rows if kind in wanted), default=None)

    def record_sync(self, finished_at: datetime, problems: list[str]) -> None:
        with self._db:
            self._db.execute(
                "INSERT INTO syncs VALUES (?, ?)", (finished_at.isoformat(), json.dumps(problems))
            )

    def last_sync(self) -> LastSync | None:
        row = self._db.execute(
            "SELECT finished_at, problems FROM syncs ORDER BY finished_at DESC LIMIT 1"
        ).fetchone()
        return LastSync(datetime.fromisoformat(row[0]), json.loads(row[1])) if row else None

    def last_activity_day(self) -> date | None:
        value = self._scalar("SELECT max(started_at) FROM activities")
        return date.fromisoformat(value[:10]) if value else None

    def last_daily_day(self) -> date | None:
        value = self._scalar("SELECT max(day) FROM daily")
        return date.fromisoformat(value) if value else None

    def activities(self) -> Frame[Activities]:
        frame = pd.read_sql_query(
            "SELECT id, started_at, type, name, duration_s, distance_m, avg_hr, "
            # Anything but true counts as no, so an odd value can't stop the rest from loading.
            "avg_power, training_load, json_type(raw, '$.isParent') IS 'true' AS is_parent, "
            f"{_number('fastestSplit_1000')} AS fastest_1km_s, "
            f"{_number('fastestSplit_10000')} AS fastest_10km_s "
            "FROM activities ORDER BY started_at",
            self._db,
        )
        # Not stored, so a change to the grouping applies to old activities too.
        frame["sport"] = frame["type"].map(sport_of)
        return Activities.validate(frame)

    def daily(self) -> Frame[Daily]:
        return Daily.validate(pd.read_sql_query("SELECT * FROM daily ORDER BY day", self._db))

    def _scalar(self, sql: str) -> str | None:
        with closing(self._db.execute(sql)) as cursor:
            return cursor.fetchone()[0]


def _number(key: str) -> str:
    """SQL for a number in Garmin's record, or null if Garmin sent something else."""
    path = f"'$.{key}'"
    return f"iif(json_type(raw, {path}) IN ('integer', 'real'), json_extract(raw, {path}), NULL)"
