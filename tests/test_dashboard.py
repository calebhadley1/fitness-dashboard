from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from fitness_dashboard import config
from fitness_dashboard.dashboard import main
from fitness_dashboard.dashboard.charts.hours import hours_chart
from fitness_dashboard.dashboard.theme import LIGHT
from fitness_dashboard.dashboard.views.metrics import RANGES
from fitness_dashboard.models.records import Activity, Summary
from fitness_dashboard.storage import Storage

NOW = datetime.combine(date.today(), time(8))
METRICS = "views/metrics.py"


@pytest.fixture
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config.load_races, "__defaults__", (tmp_path / "races.toml",))
    with Storage(config.DB_PATH) as storage:
        yield storage


def open_page(path: str = "views/goals.py") -> AppTest:
    app = AppTest.from_file(str(Path(main.__file__)), default_timeout=30).run()
    return app.switch_page(path).run()


def test_page_explains_an_empty_database(storage):
    page = open_page()
    assert not page.exception
    assert "No finished sync" in page.warning[0].value


@pytest.mark.parametrize("stored", ["nothing", "health", "activity without a duration"])
def test_page_renders_with_little_data(storage, stored):
    if stored == "health":
        storage.save_daily([Summary(day=date.today(), resting_hr=50, raw={})])
    if stored == "activity without a duration":
        storage.save_activities([Activity(id=1, started_at=NOW, type="running", raw={})])
    storage.record_sync(datetime.now(), [])
    page = open_page(METRICS)
    assert not page.exception
    assert not page.warning
    assert "Recovery" in [heading.value for heading in page.subheader]


def test_page_renders_made_up_data_in_every_range(storage):
    today = date.today()
    storage.save_activities(
        [Activity(id=1, started_at=NOW, type="running", duration_s=3600, training_load=90, raw={})]
    )
    storage.save_daily(
        Summary(day=today - timedelta(n), resting_hr=50 + n % 3, raw={})
        for n in range(40)
        if n != 5
    )
    storage.record_sync(datetime.now(), ["Made-up problem."])
    page = open_page(METRICS)
    assert not page.exception
    assert page.title[0].value == "Metrics"
    assert page.warning[0].value == "Made-up problem."
    for choice in ("6 months", "1 year"):
        page.segmented_control[0].set_value(choice).run()
        assert not page.exception


def test_the_chosen_range_survives_a_visit_to_another_page(storage):
    storage.record_sync(datetime.now(), [])
    page = open_page(METRICS)
    assert page.segmented_control[0].value == "3 months"
    page.segmented_control[0].set_value("1 year").run()
    page.switch_page("views/goals.py").run()
    page.switch_page(METRICS).run()
    assert not page.exception
    assert page.segmented_control[0].value == "1 year"
    page.segmented_control[0].set_value("6 months").run()
    assert page.segmented_control[0].value == "6 months"


def test_goals_shows_each_race_with_the_training_in_its_sports(storage):
    today = date.today()
    storage.save_activities(
        [
            Activity(id=1, started_at=NOW - timedelta(2), type="running", duration_s=7200),
            Activity(id=2, started_at=NOW - timedelta(40), type="road_biking", duration_s=3600),
        ]
    )
    storage.record_sync(datetime.now(), ["Made-up problem."])
    (config.DB_PATH.parent / "races.toml").write_text(
        f'[[race]]\nname="Tri"\nkind="triathlon"\ndate={today + timedelta(15)}\n'
        f'[[race]]\nname="Other race"\ndate={today + timedelta(73)}\nestimated=true\n'
    )
    page = open_page()
    assert not page.exception
    assert page.title[0].value == "Goals"
    assert page.warning[0].value == "Made-up problem."
    assert [race.value for race in page.metric] == ["2 wk 1 d", "About 10 wk"]
    assert any("estimated date" in c.value for c in page.caption)
    (training,) = page.dataframe
    assert training.value[
        ["Sport", "Weekly average, 4 weeks", "Last session"]
    ].to_numpy().tolist() == [
        ["Run", "0.5 h", "2 days ago"],
        ["Bike", "0.0 h", "40 days ago"],
        ["Swim", "0.0 h", "Never recorded"],
    ]
    assert any("`kind`" in c.value for c in page.caption)


@pytest.mark.parametrize("text", ["", "[[race]\n"])
def test_goals_explains_missing_or_broken_races(storage, text):
    storage.record_sync(datetime.now(), [])
    (config.DB_PATH.parent / "races.toml").write_text(text)
    page = open_page()
    assert not page.exception
    assert "races.toml" in (page.error or page.info)[0].value


@pytest.mark.parametrize("weeks", RANGES.values())
def test_weekly_bars_do_not_overlap(weeks):
    starts = pd.date_range(end="2030-03-11", periods=weeks, freq="7D")
    hours = pd.DataFrame({"week": starts, "sport": "Run", "hours": 1.0})
    chart = hours_chart(hours, LIGHT)
    left, right = (edge.sort_values() for edge in _edges(chart, "x"))
    assert (left.iloc[1:].to_numpy() > right.iloc[:-1].to_numpy()).all()
    assert "size" not in chart.to_dict()["mark"]


def test_sports_stack_within_a_week():
    week = pd.Timestamp("2030-03-11")
    hours = pd.DataFrame(
        {"week": week, "sport": ["Strength", "Run", "Swim"], "hours": [2.0, 1.5, 0.0]}
    )
    chart = hours_chart(hours, LIGHT)
    top, bottom = _edges(chart, "y")
    drawn = dict(zip(chart.data["sport"], zip(bottom, top, strict=True), strict=True))
    assert drawn == {"Run": (0, 1.5), "Strength": (1.5, 3.5)}


def _edges(chart, axis):
    encoding = chart.to_dict()["encoding"]
    return chart.data[encoding[axis]["field"]], chart.data[encoding[f"{axis}2"]["field"]]
