"""The SQLite database. All SQL lives here."""

import json
import logging
import sqlite3
from collections.abc import Iterable
from contextlib import closing
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from fitness_dashboard.sports import sport_of

log = logging.getLogger(__name__)

SCHEMA = """
CREATE TABLE IF NOT EXISTS activities (
    id INTEGER PRIMARY KEY,
    started_at TEXT NOT NULL,          -- local time
    type TEXT NOT NULL,                -- Garmin's type key
    sport TEXT NOT NULL,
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
CREATE TABLE IF NOT EXISTS syncs (finished_at TEXT NOT NULL);
"""


def _dig(record: dict[str, Any] | None, *path: str) -> Any:
    value: Any = record
    for key in path:
        if not isinstance(value, dict):
            return None
        value = value.get(key)
    return value


# Each daily column: the kind of record it comes from, and the path inside it.
DAILY_COLUMNS: dict[str, tuple[str, tuple[str, ...]]] = {
    "steps": ("summary", ("movement", "steps", "value")),
    "resting_hr": ("summary", ("heartRate", "restingValue")),
    "stress_avg": ("summary", ("stress", "avgLevel")),
    "body_battery_high": ("summary", ("bodyBattery", "maxValue")),
    "sleep_s": ("sleep", ("sleepTimeSeconds",)),
    "sleep_score": ("sleep", ("sleepScores", "overall", "value")),
    "hrv": ("hrv", ("lastNightAvg",)),
    "hrv_low": ("hrv", ("baseline", "balancedLow")),
    "hrv_high": ("hrv", ("baseline", "balancedUpper")),
    "vo2_max": ("vo2", ("generic", "vo2MaxPreciseValue")),
}


def _activity_row(record: dict[str, Any]) -> tuple[Any, ...]:
    type_key = record["activityType"]["typeKey"]
    return (
        record["activityId"],
        str(datetime.fromisoformat(record["startTimeLocal"])),
        type_key,
        sport_of(type_key),
        record.get("activityName"),
        record.get("duration"),
        record.get("distance"),
        record.get("averageHR"),
        record.get("avgPower"),
        record.get("activityTrainingLoad"),
        json.dumps(record),
    )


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

    def save_activities(self, records: Iterable[Any]) -> None:
        """Add or update activities. Malformed ones are logged and skipped."""
        rows, skipped = [], 0
        for record in records:
            try:
                rows.append(_activity_row(record))
            except (KeyError, TypeError, ValueError):
                skipped += 1
        if skipped:
            log.warning("Skipped %d malformed activities", skipped)
        with self._db:
            self._db.executemany(
                f"INSERT OR REPLACE INTO activities VALUES ({','.join('?' * 11)})", rows
            )

    def activity_ids_since(self, day: date) -> set[int]:
        rows = self._db.execute("SELECT id FROM activities WHERE started_at >= ?", (str(day),))
        return {id for (id,) in rows}

    def delete_activity(self, activity_id: int) -> None:
        with self._db:
            self._db.execute("DELETE FROM activities WHERE id = ?", (activity_id,))

    def save_daily(self, records: dict[date, dict[str, dict[str, Any]]]) -> None:
        """Store each day's records, keyed by day and then by kind."""
        names = list(DAILY_COLUMNS)
        # A kind that is missing this time must not blank out what was stored before.
        updates = ", ".join(f"{n} = coalesce(excluded.{n}, {n})" for n in names)
        with self._db:
            for day, kinds in records.items():
                values = [_dig(kinds.get(kind), *path) for kind, path in DAILY_COLUMNS.values()]
                self._db.execute(
                    f"INSERT INTO daily (day, {', '.join(names)}) "
                    f"VALUES ({','.join('?' * (len(names) + 1))}) "
                    f"ON CONFLICT (day) DO UPDATE SET {updates}",
                    (str(day), *values),
                )
                self._db.executemany(
                    "INSERT OR REPLACE INTO daily_raw VALUES (?, ?, ?)",
                    [(str(day), kind, json.dumps(raw)) for kind, raw in kinds.items()],
                )

    def record_sync(self, finished_at: datetime) -> None:
        with self._db:
            self._db.execute("INSERT INTO syncs VALUES (?)", (finished_at.isoformat(),))

    def last_sync(self) -> datetime | None:
        value = self._scalar("SELECT max(finished_at) FROM syncs")
        return datetime.fromisoformat(value) if value else None

    def last_activity_day(self) -> date | None:
        value = self._scalar("SELECT max(started_at) FROM activities")
        return date.fromisoformat(value[:10]) if value else None

    def last_daily_day(self) -> date | None:
        value = self._scalar("SELECT max(day) FROM daily")
        return date.fromisoformat(value) if value else None

    def activities(self) -> pd.DataFrame:
        frame = pd.read_sql_query(
            "SELECT id, started_at, type, sport, name, duration_s, distance_m, avg_hr, "
            "avg_power, training_load, coalesce(json_extract(raw, '$.isParent'), 0) AS is_parent "
            "FROM activities ORDER BY started_at",
            self._db,
        )
        frame["started_at"] = pd.to_datetime(frame["started_at"])
        frame["is_parent"] = frame["is_parent"].astype(bool)
        return frame

    def daily(self) -> pd.DataFrame:
        frame = pd.read_sql_query("SELECT * FROM daily ORDER BY day", self._db)
        frame["day"] = pd.to_datetime(frame["day"])
        numbers = list(DAILY_COLUMNS)
        frame[numbers] = frame[numbers].astype("float64")
        return frame

    def _scalar(self, sql: str) -> str | None:
        with closing(self._db.execute(sql)) as cursor:
            return cursor.fetchone()[0]
