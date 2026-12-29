from datetime import date

import pytest

from fitness_dashboard.config import ConfigError, load_races
from fitness_dashboard.planning.races import Race

TODAY = date(2030, 5, 1)


def test_upcoming_races_are_sorted_and_leave_out_past_ones(tmp_path):
    path = tmp_path / "races.toml"
    assert load_races(path).upcoming(TODAY) == []
    path.write_text(
        '[[race]]\nname="B"\ndate=2030-06-01\n[[race]]\nname="A"\ndate=2030-05-01\n'
        '[[race]]\nname="Past"\ndate=2030-04-30\n'
    )
    assert [race.name for race in load_races(path).upcoming(TODAY)] == ["A", "B"]


@pytest.mark.parametrize(
    "text",
    [
        '[[race]]\nname="A"\ndate="2030-05-01"\n',
        '[[race]]\nname="A"\ndate=2030-05-01T08:00:00\n',
        '[[race]]\nname="A"\n',
        '[[race]]\nname="A"\ndate=2030-05-01\nkind="marathon"\n',
        '[[race]]\nname="A"\ndate=2030-05-01\ndistances_km={Bike=0}\n',
        '[[race]]\nname="A"\ndate=2030-05-01\ndistances_km={Cycling=35}\n',
        'race = "A"\n',
        "[[race]\n",
    ],
)
def test_a_mistake_in_the_file_is_explained(tmp_path, text):
    path = tmp_path / "races.toml"
    path.write_text(text)
    with pytest.raises(ConfigError, match="races.toml is not valid"):
        load_races(path)


def test_an_estimated_date_gives_a_rough_countdown():
    race = {"name": "A", "date": date(2030, 5, 16), "target": "1:50:00"}
    assert Race.model_validate(race).countdown(TODAY) == "2 wk 1 d"
    estimated = Race.model_validate({**race, "estimated": True})
    assert estimated.countdown(TODAY) == "About 2 wk"
    assert estimated.notes == "May 16, 2030 · estimated date · target 1:50:00"


def test_a_course_can_differ_from_the_usual_distance():
    half = {"name": "A", "date": TODAY, "kind": "half marathon"}
    assert Race.model_validate(half).distances == {"Run": 21.1}
    race = {"name": "A", "date": TODAY, "kind": "triathlon"}
    assert Race.model_validate(race).distances == {"Swim": 1.5, "Bike": 40, "Run": 10}
    shorter = Race.model_validate({**race, "distances_km": {"Bike": 35}})
    assert shorter.distances == {"Swim": 1.5, "Bike": 35, "Run": 10}
