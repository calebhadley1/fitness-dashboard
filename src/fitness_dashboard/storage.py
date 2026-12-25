"""The SQLite database. All SQL lives here."""

import json
import sqlite3
from collections.abc import Iterable, Mapping
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from typing import NamedTuple

import pandas as pd

from fitness_dashboard.records import DAILY_KINDS, Activity, Daily
from fitness_dashboard.sports import sport_of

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


ACTIVITY_NUMBERS = ["duration_s", "distance_m", "avg_hr", "avg_power", "training_load"]
DAILY_COLUMNS = [
    name
    for kind in DAILY_KINDS.values()
    for name in kind.model_fields
    if name not in ("raw", "day")
]


class LastSync(NamedTuple):
    finished_at: datetime
    problems: list[str]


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
                values = a.model_dump(exclude={"raw"})
                values["started_at"] = a.started_at.isoformat(sep=" ", timespec="seconds")
                values["raw"] = json.dumps(a.raw)
                # A value we could not read must not blank out what was stored before.
                updates = ", ".join(f"{n} = excluded.{n}" for n in values if n not in a.unread)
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

    def save_daily(self, records: Iterable[Daily]) -> None:
        """Store daily records. Those of the same day share a row."""
        kinds = {model: kind for kind, model in DAILY_KINDS.items()}
        with self._db:
            for record in records:
                values = record.model_dump(exclude={"raw", "day"})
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
                    (str(record.day), kinds[type(record)], json.dumps(record.raw)),
                )

    def add_unread(self, kind: str, start: date) -> None:
        """Remember that records of this kind, from this day on, need another try."""
        with self._db:
            self._db.execute("INSERT INTO unread VALUES (?, ?)", (kind, str(start)))

    def replace_unread(self, starts: Mapping[str, date]) -> None:
        with self._db:
            self._db.execute("DELETE FROM unread")
            self._db.executemany(
                "INSERT INTO unread VALUES (?, ?)", [(k, str(day)) for k, day in starts.items()]
            )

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

    def activities(self) -> pd.DataFrame:
        frame = pd.read_sql_query(
            "SELECT id, started_at, type, name, duration_s, distance_m, avg_hr, "
            "avg_power, training_load, coalesce(json_extract(raw, '$.isParent'), 0) AS is_parent "
            "FROM activities ORDER BY started_at",
            self._db,
        )
        frame["started_at"] = pd.to_datetime(frame["started_at"])
        frame["is_parent"] = frame["is_parent"].astype(bool)
        # A column without any value would otherwise not count as numbers.
        frame[ACTIVITY_NUMBERS] = frame[ACTIVITY_NUMBERS].astype("float64")
        # Not stored, so a change to the grouping applies to old activities too.
        frame["sport"] = frame["type"].map(sport_of)
        return frame

    def daily(self) -> pd.DataFrame:
        frame = pd.read_sql_query("SELECT * FROM daily ORDER BY day", self._db)
        frame["day"] = pd.to_datetime(frame["day"])
        frame[DAILY_COLUMNS] = frame[DAILY_COLUMNS].astype("float64")
        return frame

    def _scalar(self, sql: str) -> str | None:
        with closing(self._db.execute(sql)) as cursor:
            return cursor.fetchone()[0]
