import pytest

from fitness_dashboard import units


@pytest.mark.parametrize(
    ("hours", "written"),
    [
        (0, "0 min"),
        (0.75, "45 min"),
        (0.999, "1 hour"),  # Not "60 min"
        (1.5, "1 hour 30 min"),
        (2, "2 hours"),
        (11.75, "11 hours 45 min"),
    ],
)
def test_hours_are_written_as_hours_and_minutes(hours, written):
    assert units.hours(hours) == written


def test_kilometers_come_with_miles():
    assert units.distance(5) == "5 km (3.1 mi)"
    assert units.distance(21.1) == "21.1 km (13.1 mi)"
    assert units.distance(1.5, digits=2) == "1.5 km (0.93 mi)"
    assert units.pace(300) == "5:00 /km (8:03 /mi)"
    assert units.speed(25) == "25.0 km/h (15.5 mph)"
