from datetime import date

import pytest

from fitness_dashboard.storage import Storage
from fitness_dashboard.sync import PAGE, Sync

TODAY = date(2030, 3, 15)


def activity(id: int, day: str, type_key: str = "running") -> dict:
    return {
        "activityId": id,
        "startTimeLocal": f"{day} 08:00:00",
        "activityType": {"typeKey": type_key},
        "duration": 3600.0,
        "activityTrainingLoad": 100.0,
    }


class FakeGarmin:
    def __init__(self, activities: list[dict]) -> None:
        self.all = activities
        self.ranges: list[tuple[date, date]] = []
        self.hrv: int | None = 50
        self.fail_after: int | None = None
        self.unlisted: set[int] = set()  # Exist, but are missing from the search results.
        self.bad_days: list = []

    def search_activities(self, *, start, limit, start_date):
        kept = [
            a
            for a in self.all
            if not start_date or not a or a.get("startTimeLocal", "9") >= str(start_date)
        ]
        return kept[start : start + limit]

    def has_activity(self, activity_id):
        return activity_id in self.unlisted or any(
            a.get("activityId") == activity_id for a in self.all
        )

    def get_daily_summaries(self, start_date, end_date):
        if self.fail_after == len(self.ranges):
            raise ConnectionError
        self.ranges.append((start_date, end_date))
        return {
            "data": [
                *self.bad_days,
                {"calendarDate": str(end_date), "heartRate": {"restingValue": 48}},
            ]
        }

    def get_daily_sleep_summaries(self, start_date, end_date):
        return [{"calendarDate": str(end_date), "sleepTimeSeconds": 27000, "sleepScores": None}]

    def get_daily_hrv_summaries(self, start_date, end_date):
        if self.hrv is None:
            return None
        return {"hrvSummaries": [{"calendarDate": str(end_date), "lastNightAvg": self.hrv}]}

    def get_daily_vo2_max(self, start_date, end_date):
        return [{"generic": None, "cycling": None}]


def run(garmin: FakeGarmin, storage: Storage, **kwargs) -> None:
    Sync(garmin, storage, sleep=lambda _: None).run(TODAY, **kwargs)


def test_first_sync_reads_every_page_and_a_year_of_days_without_gaps():
    garmin = FakeGarmin([activity(i, "2029-01-01") for i in range(PAGE * 2 + 5)])
    storage = Storage(":memory:")
    run(garmin, storage)
    assert len(storage.activities()) == PAGE * 2 + 5
    assert garmin.ranges[0][0] == date(2029, 3, 15)
    assert garmin.ranges[-1][1] == TODAY
    for (_, end), (start, _) in zip(garmin.ranges, garmin.ranges[1:], strict=False):
        assert (start - end).days == 1


def test_second_sync_updates_edits_and_drops_deletions_but_keeps_old_history():
    storage = Storage(":memory:")
    run(
        FakeGarmin(
            [activity(1, "2029-01-01"), activity(2, "2030-03-10"), activity(3, "2030-03-12")]
        ),
        storage,
    )
    run(FakeGarmin([activity(3, "2030-03-12", "road_biking")]), storage)
    stored = storage.activities()
    assert stored["id"].tolist() == [1, 3]
    assert stored["sport"].tolist() == ["Run", "Bike"]


def test_an_incomplete_answer_does_not_delete_activities():
    storage = Storage(":memory:")
    everything = [activity(i, "2030-03-12") for i in range(1, 6)]
    run(FakeGarmin(everything), storage)
    garmin = FakeGarmin(everything[:1])
    garmin.unlisted = {2, 3, 4, 5}
    run(garmin, storage)
    assert len(storage.activities()) == 5


def test_many_missing_activities_are_kept_without_asking_about_each(caplog):
    storage = Storage(":memory:")
    run(FakeGarmin([activity(i, "2030-03-12") for i in range(250)]), storage)
    run(FakeGarmin([]), storage)
    assert len(storage.activities()) == 250
    assert "250 stored activities" in caplog.text


@pytest.mark.parametrize("bad", [{"activityId": 2}, None, {**activity(2, "x"), "activityType": 1}])
def test_a_malformed_activity_is_skipped_and_logged(bad, caplog):
    storage = Storage(":memory:")
    run(FakeGarmin([activity(1, "2030-03-12"), bad, activity(3, "2030-03-13")]), storage)
    assert storage.activities()["id"].tolist() == [1, 3]
    assert "Skipped 1 malformed" in caplog.text


@pytest.mark.parametrize("bad", [None, {}, {"calendarDate": "soon"}])
def test_a_malformed_day_is_skipped_and_logged(bad, caplog):
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.bad_days = [bad]
    run(garmin, storage)
    assert storage.daily().iloc[-1]["resting_hr"] == 48
    assert "Skipped 1 malformed" in caplog.text


def test_a_missing_record_keeps_the_stored_value():
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    run(garmin, storage)
    garmin.hrv = None
    run(garmin, storage)
    last = storage.daily().iloc[-1]
    assert (last["hrv"], last["resting_hr"], last["sleep_s"]) == (50, 48, 27000)


def test_an_interrupted_sync_resumes_from_the_saved_days():
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.fail_after = 3
    try:
        run(garmin, storage)
    except ConnectionError:
        pass
    reached = garmin.ranges[-1][1]
    garmin.fail_after = None
    garmin.ranges.clear()
    run(garmin, storage)
    assert garmin.ranges[0][0] <= reached
    assert garmin.ranges[-1][1] == TODAY


def test_since_fetches_older_days_again():
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    run(garmin, storage)
    garmin.ranges.clear()
    run(garmin, storage, since=date(2028, 1, 1))
    assert garmin.ranges[0][0] == date(2028, 1, 1)
