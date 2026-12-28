from datetime import date

import pytest

from fitness_dashboard.config import ROOT, ConfigError, load_plan

WEEK = "swim=1, bike=1.5, run=1, strength=0.5, class=1, longest_run_km=6"


def plan_text(*starts: str, week: str = WEEK) -> str:
    weeks = ",".join(f"{{start={start}, {week}}}" for start in starts)
    return f'[[phase]]\nname="Base"\nweeks=[{weeks}]\n'


def test_the_example_is_valid():
    plan = load_plan(ROOT / "plan.example.toml")
    assert [plan.phase_label(week) for week in plan.weeks] == [
        "Base, week 1 of 2",
        "Base, week 2 of 2",
        "Build, week 1 of 1",
    ]


def test_position_stays_inside_the_plan(tmp_path):
    path = tmp_path / "plan.toml"
    assert load_plan(path).weeks == []
    path.write_text(plan_text("2030-03-04", "2030-03-11", "2030-03-18"))
    plan = load_plan(path)
    assert plan.weeks[0].total == 5
    days = [(1, 1), (3, 10), (3, 11), (3, 17), (3, 18), (6, 1)]
    assert [plan.position(date(2030, *day)) for day in days] == [0, 0, 1, 1, 2, 2]


@pytest.mark.parametrize(
    ("text", "problem"),
    [
        (plan_text("2030-03-05"), "not a Monday"),
        (plan_text("2030-03-04", "2030-03-18"), "the week after 2030-03-04"),
        (plan_text("2030-03-04", "2030-03-04"), "the week after 2030-03-04"),
        (plan_text('"2030-03-04"'), "valid date"),
        (plan_text("2030-03-04", week=WEEK.replace("swim=1", "swim=-1")), "greater than"),
        (plan_text("2030-03-04", week=WEEK.replace("swim", "swimm")), "swimm"),
        ('[[phase]]\nname="Base"\nweeks=[]\n', "at least 1"),
        ("[[phase]\n", "not valid"),
    ],
)
def test_a_mistake_in_the_plan_is_explained(tmp_path, text, problem):
    path = tmp_path / "plan.toml"
    path.write_text(text)
    with pytest.raises(ConfigError, match=problem):
        load_plan(path)
