from datetime import date

import pytest

from fitness_dashboard.config import ConfigError, load_races
from fitness_dashboard.models.races import Race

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
