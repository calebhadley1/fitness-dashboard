import stat
from datetime import datetime

import pandas as pd
import pytest

from fitness_dashboard.store.records import Activity
from fitness_dashboard.store.storage import Storage


def test_a_date_far_in_the_future_can_be_loaded():
    # A watch with a wrong clock can send one. Nanoseconds only reach the year 2262.
    started = datetime(2300, 1, 2, 8, 30)
    with Storage(":memory:") as storage:
        storage.save_activities([Activity(id=1, started_at=started, type="running", raw={})])
        assert storage.activities()["started_at"].to_list() == [pd.Timestamp(started)]


def test_columns_without_any_value_still_count_as_numbers():
    with Storage(":memory:") as storage:
        storage.save_activities(
            [Activity(id=1, started_at=datetime(2030, 3, 15), type="running", raw={})]
        )
        assert storage.activities()["duration_s"].dtype == "float64"
        assert storage.daily()["hrv"].dtype == "float64"


def test_a_fastest_time_that_is_not_a_number_is_missing():
    raws = [{"fastestSplit_1000": 280.5}, {"fastestSplit_1000": "4:40"}, {}]
    with Storage(":memory:") as storage:
        storage.save_activities(
            Activity(id=n, started_at=datetime(2030, 3, n), type="running", raw=raw)
            for n, raw in enumerate(raws, start=1)
        )
        times = storage.activities()["fastest_1km_s"]
    assert times.iloc[0] == 280.5
    assert times.isna().to_list() == [False, True, True]


@pytest.mark.parametrize("odd", [[], {"a": 1}, "yes", None])
def test_an_odd_race_mark_does_not_stop_the_activities_from_loading(odd):
    raws = [{"isParent": True}, {"isParent": False}, {"isParent": odd}, {}]
    with Storage(":memory:") as storage:
        storage.save_activities(
            Activity(id=n, started_at=datetime(2030, 3, n), type="running", raw=raw)
            for n, raw in enumerate(raws, start=1)
        )
        assert storage.activities()["is_parent"].to_list() == [True, False, False, False]


def test_only_the_owner_can_open_the_data_folder(tmp_path):
    with Storage(tmp_path / "data" / "test.db"):
        assert stat.S_IMODE((tmp_path / "data").stat().st_mode) == 0o700
