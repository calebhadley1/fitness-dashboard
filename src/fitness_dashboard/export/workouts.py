"""Writes planned workouts as FIT files, the format that Garmin's watches read."""

from collections.abc import Iterable
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

from garmin_fit_sdk import Encoder, Profile

from fitness_dashboard.planning.sessions import Length, Part, PlannedSession, WorkoutStep

SPORTS: dict[Part, dict[str, str]] = {
    "Swim": {"sport": "swimming", "sub_sport": "lap_swimming"},
    "Bike": {"sport": "cycling"},
    "Run": {"sport": "running"},
}
# FIT counts time in milliseconds and distance in centimeters.
UNITS = {"min": ("time", 60_000), "s": ("time", 1000), "m": ("distance", 100)}


class WorkoutExport:
    """A file for each of the sessions that has a workout."""

    def __init__(self, sessions: Iterable[PlannedSession], created: datetime) -> None:
        self._created = created  # With a time zone.
        # A part has at most one session a day, so no two files have the same name.
        self._files = {f"{s.day} {s.part}.fit": self._encode(s) for s in sessions if s.workout}

    def write(self, folder: Path) -> list[Path]:
        """Replaces the files of an earlier export of these sessions."""
        folder.mkdir(parents=True, exist_ok=True)
        for name, content in self._files.items():
            (folder / name).write_bytes(content)
        return [folder / name for name in self._files]

    def zipped(self) -> bytes:
        """All files in one, because a browser downloads one at a time."""
        archive = BytesIO()
        with ZipFile(archive, "w") as z:
            for name, content in self._files.items():
                z.writestr(name, content)
        return archive.getvalue()

    def _encode(self, session: PlannedSession) -> bytes:
        steps = _fit_steps(session.workout)
        encoder = Encoder()
        encoder.on_mesg(
            Profile["mesg_num"]["FILE_ID"],
            {
                "type": "workout",
                "manufacturer": "development",
                "product": 0,
                "time_created": self._created,
                # Different for each file, and the same when it is exported again.
                "serial_number": session.day.toordinal() * 10 + list(SPORTS).index(session.part),
            },
        )
        encoder.on_mesg(
            Profile["mesg_num"]["WORKOUT"],
            {
                "wkt_name": f"{session.day:%b} {session.day.day} {session.name}",
                "num_valid_steps": len(steps),
                **SPORTS[session.part],
            },
        )
        for index, step in enumerate(steps):
            encoder.on_mesg(Profile["mesg_num"]["WORKOUT_STEP"], {"message_index": index, **step})
        return bytes(encoder.close())


def _fit_steps(workout: Iterable[WorkoutStep]) -> list[dict[str, Any]]:
    steps: list[dict[str, Any]] = []
    for step in workout:
        first = len(steps)
        steps.append(_fit_step(step.name, step.length, "active"))
        if step.rest:
            steps.append(_fit_step("Rest", step.rest, "rest"))
        if step.times > 1:
            steps.append(
                {
                    "duration_type": "repeat_until_steps_cmplt",
                    "duration_value": first,  # Back to this step.
                    "target_value": step.times,
                }
            )
    return steps


def _fit_step(name: str, length: Length | None, intensity: str) -> dict[str, Any]:
    step = {"wkt_step_name": name, "intensity": intensity, "target_type": "open"}
    if length is None:
        return {**step, "duration_type": "open"}
    amount, unit = length.split()
    duration_type, scale = UNITS[unit]
    return {**step, "duration_type": duration_type, "duration_value": int(amount) * scale}
