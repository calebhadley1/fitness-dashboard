from datetime import date, datetime, timedelta
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from fitness_dashboard import config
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


def test_page_renders_made_up_data_in_every_range(storage):
    today = date.today()
    storage.save_activities(
        [
            {
                "activityId": 1,
                "startTimeLocal": f"{today} 08:00:00",
                "activityType": {"typeKey": "running"},
                "duration": 3600,
                "activityTrainingLoad": 90,
            }
        ],
        None,
    )
    storage.save_daily(
        {
            today - timedelta(n): {"summary": {"heartRate": {"restingValue": 50 + n % 3}}}
            for n in range(40)
            if n != 5
        }
    )
    storage.record_sync(datetime.now())
    (config.DB_PATH.parent / "races.toml").write_text(
        f'[[race]]\nname = "Test race"\ndate = {today + timedelta(15)}\n'
        f'[[race]]\nname = "Later race"\ndate = {today + timedelta(73)}\nestimated = true\n'
    )
    page = AppTest.from_file(str(PAGE), default_timeout=30).run()
    assert not page.exception
    assert page.metric[0].value == "2 wk 1 d"
    assert page.metric[1].value == "About 10 wk"
    assert any("estimated date" in c.value for c in page.caption)
    for choice in ("6 months", "1 year"):
        page.segmented_control[0].set_value(choice).run()
        assert not page.exception
