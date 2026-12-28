from datetime import datetime

import pandas as pd

from fitness_dashboard.models.records import Activity
from fitness_dashboard.storage import Storage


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
