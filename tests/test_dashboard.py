from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from fitness_dashboard import config, dashboard
from fitness_dashboard.records import Activity, Summary
from fitness_dashboard.storage import Storage

PAGE = Path(config.__file__).with_name("dashboard.py")


@pytest.fixture
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config.load_races, "__defaults__", (tmp_path / "races.toml",))
    with Storage(config.DB_PATH) as storage:
        yield storage


def test_page_explains_an_empty_database(storage):
    page = AppTest.from_file(str(PAGE), default_timeout=30).run()
    assert not page.exception
    assert "No finished sync" in page.warning[0].value


@pytest.mark.parametrize("stored", ["nothing", "health", "activity without a duration"])
def test_page_renders_with_little_data(storage, stored):
    today = str(date.today())
    if stored == "health":
        storage.save_daily(
            [Summary.read({"calendarDate": today, "heartRate": {"restingValue": 50}})]
        )
    if stored == "activity without a duration":
        record = {"activityId": 1, "startTimeLocal": today, "activityType": {"typeKey": "running"}}
        storage.save_activities([Activity.read(record)])
    storage.record_sync(datetime.now(), [])
    page = AppTest.from_file(str(PAGE), default_timeout=30).run()
    assert not page.exception
    assert not page.warning
    assert "Recovery" in [heading.value for heading in page.subheader]


def test_page_renders_made_up_data_in_every_range(storage):
    today = date.today()
    storage.save_activities(
        [
            Activity.read(
                {
                    "activityId": 1,
                    "startTimeLocal": f"{today} 08:00:00",
                    "activityType": {"typeKey": "running"},
                    "duration": 3600,
                    "activityTrainingLoad": 90,
                }
            )
        ]
    )
    storage.save_daily(
        Summary.read(
            {
                "calendarDate": str(today - timedelta(n)),
                "heartRate": {"restingValue": 50 + n % 3},
            }
        )
        for n in range(40)
        if n != 5
    )
    storage.record_sync(datetime.now(), ["Made-up problem."])
    (config.DB_PATH.parent / "races.toml").write_text(
        f'[[race]]\nname = "Test race"\ndate = {today + timedelta(15)}\n'
        f'[[race]]\nname = "Later race"\ndate = {today + timedelta(73)}\nestimated = true\n'
    )
    page = AppTest.from_file(str(PAGE), default_timeout=30).run()
    assert not page.exception
    assert page.warning[0].value == "Made-up problem."
    assert page.metric[0].value == "2 wk 1 d"
    assert page.metric[1].value == "About 10 wk"
    assert any("estimated date" in c.value for c in page.caption)
    for choice in ("6 months", "1 year"):
        page.segmented_control[0].set_value(choice).run()
        assert not page.exception


@pytest.mark.parametrize("weeks", dashboard.RANGES.values())
def test_weekly_bars_do_not_overlap(weeks):
    starts = pd.date_range(end="2030-03-11", periods=weeks, freq="7D")
    hours = pd.DataFrame({"week": starts, "sport": "Run", "hours": 1.0})
    chart = dashboard.hours_chart(hours, dashboard.LIGHT)
    left, right = (edge.sort_values() for edge in _edges(chart, "x"))
    assert (left.iloc[1:].to_numpy() > right.iloc[:-1].to_numpy()).all()
    assert "size" not in chart.to_dict()["mark"]


def test_sports_stack_within_a_week():
    week = pd.Timestamp("2030-03-11")
    hours = pd.DataFrame(
        {"week": week, "sport": ["Strength", "Run", "Swim"], "hours": [2.0, 1.5, 0.0]}
    )
    chart = dashboard.hours_chart(hours, dashboard.LIGHT)
    top, bottom = _edges(chart, "y")
    drawn = dict(zip(chart.data["sport"], zip(bottom, top, strict=True), strict=True))
    assert drawn == {"Run": (0, 1.5), "Strength": (1.5, 3.5)}


def _edges(chart, axis):
    encoding = chart.to_dict()["encoding"]
    return chart.data[encoding[axis]["field"]], chart.data[encoding[f"{axis}2"]["field"]]
