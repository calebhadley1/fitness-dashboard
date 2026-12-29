import shutil
from datetime import UTC, date, datetime
from io import BytesIO
from pathlib import Path
from typing import Any
from zipfile import ZipFile

import pytest
from garmin_fit_sdk import Decoder, Stream
from pydantic import ValidationError
from typer.testing import CliRunner

from fitness_dashboard import cli, config
from fitness_dashboard.export.workouts import WorkoutExport
from fitness_dashboard.planning.sessions import PlannedSession, Session, WorkoutStep

NOW = datetime(2030, 3, 1, 12, tzinfo=UTC)
INTERVALS = (
    WorkoutStep(name="Easy", length="10 min"),
    WorkoutStep(name="Hard", length="8 min", times=4, rest="90 s"),
    WorkoutStep(name="Easy"),
)


def session(part: Any, workout: tuple[WorkoutStep, ...], day: int = 6) -> PlannedSession:
    return PlannedSession(date(2030, 3, day), "Made-up", part, 60, None, "", workout)


def read(path: Path) -> dict[str, Any]:
    assert Decoder(Stream.from_file(path)).check_integrity()
    messages, errors = Decoder(Stream.from_file(path)).read()
    assert not errors
    return messages


def test_a_workout_can_be_read_back(tmp_path):
    [path] = WorkoutExport([session("Bike", INTERVALS)], NOW).write(tmp_path)
    messages = read(path)

    assert path.name == "2030-03-06 Bike.fit"
    assert messages["file_id_mesgs"][0]["type"] == "workout"
    assert messages["file_id_mesgs"][0]["time_created"] == NOW
    workout = messages["workout_mesgs"][0]
    assert (workout["wkt_name"], workout["sport"]) == ("Mar 6 Made-up", "cycling")
    easy, hard, rest, repeat, end = messages["workout_step_mesgs"]
    assert workout["num_valid_steps"] == 5
    assert (easy["wkt_step_name"], easy["duration_time"]) == ("Easy", 600)
    assert (hard["wkt_step_name"], hard["duration_time"], hard["intensity"]) == (
        "Hard",
        480,
        "active",
    )
    assert (rest["duration_time"], rest["intensity"]) == (90, "rest")
    assert (repeat["duration_step"], repeat["repeat_steps"]) == (1, 4)
    assert end["duration_type"] == "open"


@pytest.mark.parametrize(("times", "repeats"), [(1, []), (2, [2])])
def test_two_times_is_already_a_repeat(tmp_path, times, repeats):
    steps = (WorkoutStep(name="Hard", length="1 min", times=times),)
    path = WorkoutExport([session("Run", steps)], NOW).write(tmp_path)[0]
    written = read(path)["workout_step_mesgs"]
    assert [step["repeat_steps"] for step in written if "repeat_steps" in step] == repeats


def test_a_swim_is_measured_in_meters(tmp_path):
    steps = (WorkoutStep(name="Drills", length="50 m", times=8),)
    [path] = WorkoutExport([session("Swim", steps)], NOW).write(tmp_path)
    messages = read(path)

    assert messages["workout_mesgs"][0]["sub_sport"] == "lap_swimming"
    drills, repeat = messages["workout_step_mesgs"]
    assert drills["duration_distance"] == 50
    assert (repeat["duration_step"], repeat["repeat_steps"]) == (0, 8)


def test_every_file_has_its_own_identity(tmp_path):
    sessions = [
        session("Bike", INTERVALS),
        session("Run", INTERVALS),
        session("Bike", INTERVALS, 7),
    ]
    paths = WorkoutExport([*sessions, session("Bike", (), 8)], NOW).write(tmp_path)

    assert len(paths) == 3  # The last session has no workout.
    assert len({read(path)["file_id_mesgs"][0]["serial_number"] for path in paths}) == 3


def test_the_zip_has_the_same_files(tmp_path):
    export = WorkoutExport([session("Bike", INTERVALS), session("Run", INTERVALS)], NOW)
    with ZipFile(BytesIO(export.zipped())) as archive:
        zipped = {name: archive.read(name) for name in archive.namelist()}

    assert zipped == {path.name: path.read_bytes() for path in export.write(tmp_path)}
    assert len(zipped) == 2


@pytest.mark.parametrize("length", ["8", "8 minutes", "0 min", "1.5 min", "-5 s"])
def test_a_length_needs_a_number_and_a_unit(length):
    with pytest.raises(ValidationError, match="length"):
        WorkoutStep(name="Hard", length=length)


def test_only_a_sport_has_a_workout():
    with pytest.raises(ValidationError, match="its part is Strength"):
        Session(day="Mon", name="Lifting", part="Strength", workout=INTERVALS)


@pytest.fixture
def exported(tmp_path):
    shutil.copy(config.ROOT / "plan.example.toml", tmp_path / "plan.toml")
    return config.WORKOUTS


def test_the_command_writes_the_files_of_a_week(exported):
    result = CliRunner().invoke(cli.cli, ["export", "--week", "2027-02-10"])

    assert result.exit_code == 0, result.stderr
    assert [path.name for path in exported.iterdir()] == ["2027-02-10 Bike.fit"]
    assert "2027-02-10 Bike.fit" in result.stdout


@pytest.mark.parametrize(
    ("week", "message"),
    [("2027-02-16", "No session in the week of 2027-02-15"), ("2020-01-01", "not in your plan")],
)
def test_the_command_says_why_there_is_nothing(exported, week, message):
    result = CliRunner().invoke(cli.cli, ["export", "--week", week])

    assert result.exit_code == 1
    assert message in result.stderr
