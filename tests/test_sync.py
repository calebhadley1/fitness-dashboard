from datetime import date, timedelta

import pytest
from garmin_personal_api import HttpError

from fitness_dashboard.analysis import TrainingHistory
from fitness_dashboard.app import sync_all
from fitness_dashboard.garmin.source import PAGE, GarminSource
from fitness_dashboard.store.storage import Storage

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
        self.broken_checks: set[int] = set()

    def search_activities(self, *, start, limit, start_date):
        kept = [
            a
            for a in self.all
            if not start_date or not a or a.get("startTimeLocal", "9") >= str(start_date)
        ]
        return kept[start : start + limit]

    def get_activity(self, activity_id):
        exists = activity_id in self.unlisted or any(
            a.get("activityId") == activity_id for a in self.all
        )
        if activity_id in self.broken_checks or not exists:
            status = 403 if activity_id in self.broken_checks else 404
            raise HttpError(status_code=status, method="GET", url="", response_text="")
        return {}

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
        usual = {"balancedLow": 40, "balancedUpper": 60}
        night = {"calendarDate": str(end_date), "lastNightAvg": self.hrv, "baseline": usual}
        return {"hrvSummaries": [night]}

    def get_daily_vo2_max(self, start_date, end_date):
        return []


def run(garmin: FakeGarmin, storage: Storage, today: date = TODAY, **kwargs) -> list[str]:
    source = GarminSource(garmin, sleep=lambda _: None)
    return sync_all(source, storage, today, **kwargs).problems


def unreadable(count: int, kind: str) -> str:
    records = "record" if count == 1 else "records"
    return f"Could not fully read {count} {kind} {records}. The next sync tries again."


def days_covered(garmin: FakeGarmin) -> set[date]:
    return {
        start + timedelta(n) for start, end in garmin.ranges for n in range((end - start).days + 1)
    }


def test_first_sync_reads_every_page_and_a_year_of_days_without_gaps():
    garmin = FakeGarmin([activity(i, "2029-01-01") for i in range(1, PAGE * 2 + 6)])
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
    run(FakeGarmin([activity(i, "2030-03-12") for i in range(1, 251)]), storage)
    run(FakeGarmin([]), storage)
    assert len(storage.activities()) == 250
    assert "250 stored activities" in caplog.text


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {"activityId": 2},
        {**activity(2, "x"), "activityType": 1},
        {**activity(2, "2030-03-12"), "activityId": None},
        {**activity(2, "2030-03-12"), "activityId": "x"},
        {**activity(2, "2030-03-12"), "startTimeLocal": "2030-03-12T08:00:00Z"},
    ],
)
def test_a_malformed_activity_is_skipped_and_logged(bad, caplog):
    storage = Storage(":memory:")
    garmin = FakeGarmin([activity(1, "2030-03-12"), bad, activity(3, "2030-03-13")])
    run(garmin, storage)
    assert run(garmin, storage) == [unreadable(1, "activity")]
    assert storage.activities()["id"].tolist() == [1, 3]
    assert "Could not fully read 1 " in caplog.text


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        {"calendarDate": "soon"},
    ],
)
def test_a_malformed_day_is_skipped_and_counted(bad):
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.bad_days = [bad]
    assert run(garmin, storage) == [unreadable(len(garmin.ranges), "daily summary")]
    assert storage.daily().iloc[-1]["resting_hr"] == 48


def test_a_night_without_sleep_is_not_malformed():
    """Garmin sends a placeholder with an empty date for each one."""
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.get_daily_sleep_summaries = lambda start, end: [{"calendarDate": None, "retro": False}]
    assert run(garmin, storage) == []
    garmin.get_daily_sleep_summaries = lambda start, end: [{"date": "2030-03-12"}]
    assert run(garmin, storage) == [unreadable(1, "sleep")]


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
    assert min(days_covered(garmin)) == date(2028, 1, 1)
    assert len(days_covered(garmin)) == (TODAY - date(2028, 1, 1)).days + 1


def test_a_recent_since_does_not_skip_days_or_activities():
    garmin, storage = FakeGarmin([activity(1, "2030-01-01")]), Storage(":memory:")
    run(garmin, storage, date(2030, 1, 31))
    garmin.all.append(activity(2, "2030-02-10"))
    run(garmin, storage, since=date(2030, 3, 10))
    assert date(2030, 2, 15) in days_covered(garmin)
    assert storage.activities()["id"].tolist() == [1, 2]


def test_an_interrupted_backfill_leaves_no_hole():
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    run(garmin, storage)
    first = min(days_covered(garmin))
    garmin.fail_after = len(garmin.ranges) + 18  # Past the days already stored
    with pytest.raises(ConnectionError):
        run(garmin, storage, since=date(2025, 1, 1))
    covered = days_covered(garmin)
    assert min(covered) < first
    assert len(covered) == (TODAY - min(covered)).days + 1


def test_a_future_dated_activity_does_not_hide_new_ones():
    garmin, storage = FakeGarmin([activity(1, "2040-01-01")]), Storage(":memory:")
    run(garmin, storage)
    garmin.all.append(activity(2, "2030-03-14"))
    run(garmin, storage)
    assert storage.activities()["id"].tolist() == [2, 1]


def test_a_failed_deletion_check_keeps_the_activity_and_the_health_data(caplog):
    storage = Storage(":memory:")
    kept, gone, broken = (activity(i, "2030-03-12") for i in (1, 2, 3))
    run(FakeGarmin([kept, gone, broken]), storage)
    garmin = FakeGarmin([kept])
    garmin.broken_checks = {3}
    run(garmin, storage)
    assert storage.activities()["id"].tolist() == [1, 3]
    assert garmin.ranges[-1][1] == TODAY
    assert "403" in caplog.text


def test_an_unreadable_kind_is_reported_and_the_rest_is_saved():
    storage = Storage(":memory:")
    renamed = [{"activityId": i, "start": "2030-03-12"} for i in range(5)]
    problems = run(FakeGarmin(renamed), storage)
    assert problems == [unreadable(5, "activity")]
    assert storage.daily().iloc[-1]["resting_hr"] == 48


def test_a_changed_answer_format_is_reported():
    garmin = FakeGarmin([activity(1, "2030-03-12")])
    garmin.get_daily_summaries = lambda start, end: {"rows": []}
    problems = run(garmin, Storage(":memory:"))
    assert problems == [unreadable(14, "daily summary")]  # One for each four weeks.


def test_one_bad_record_of_a_rare_kind_does_not_fail_the_sync():
    garmin = FakeGarmin([activity(1, "2030-03-12")])
    garmin.get_daily_vo2_max = lambda start, end: (
        [{"generic": {"calendarDate": "soon"}}] if end == TODAY else []
    )
    assert run(garmin, Storage(":memory:")) == [unreadable(1, "VO2 max")]


def every_night(start, end):
    days = [start + timedelta(n) for n in range((end - start).days + 1)]
    return [{"calendarDate": str(day), "sleepTimeSeconds": 28000} for day in days]


def test_days_that_could_not_be_read_are_filled_in_once_they_can_be():
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.get_daily_sleep_summaries = every_night
    run(garmin, storage)
    garmin.get_daily_sleep_summaries = lambda start, end: [{"date": "2030-03-20"}]
    for n in range(1, 31):
        assert run(garmin, storage, TODAY + timedelta(n))
    garmin.get_daily_sleep_summaries = every_night
    assert run(garmin, storage, TODAY + timedelta(31)) == []
    nights = storage.daily().set_index("day")["sleep_s"].dropna()
    assert len(nights) == 365 + 31 + 1
    garmin.ranges.clear()
    run(garmin, storage, TODAY + timedelta(32))
    assert len(garmin.ranges) == 1  # Back to the usual two weeks.


def test_an_interrupted_sync_remembers_what_it_could_not_read():
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.get_daily_sleep_summaries = lambda start, end: [{"date": "2029-03-20"}]
    garmin.fail_after = 10
    with pytest.raises(ConnectionError):
        run(garmin, storage)
    garmin.fail_after = None
    garmin.get_daily_sleep_summaries = every_night
    assert run(garmin, storage) == []
    assert storage.daily()["sleep_s"].notna().sum() == 366


def test_an_activity_that_could_not_be_read_is_fetched_again_later():
    storage = Storage(":memory:")
    bad = {**activity(1, "2029-06-01"), "startTimeLocal": None}
    run(FakeGarmin([bad, activity(2, "2030-03-12")]), storage)
    fixed = FakeGarmin([activity(1, "2029-06-01"), activity(2, "2030-03-12")])
    assert run(fixed, storage) == []
    assert storage.activities()["id"].tolist() == [1, 2]


def test_one_unreadable_value_keeps_the_rest_of_the_record():
    storage = Storage(":memory:")
    run(FakeGarmin([{**activity(1, "2030-03-12"), "averageHR": 140}]), storage)
    changed = {**activity(1, "2030-03-12"), "averageHR": "n/a", "duration": 1800}
    assert run(FakeGarmin([changed]), storage) == [unreadable(1, "activity")]
    row = storage.activities().iloc[0]
    assert (row["duration_s"], row["avg_hr"]) == (1800, 140)  # Garmin's last readable value.


@pytest.mark.parametrize("bad", [[1], {"restingValue": [1]}, 48])
def test_a_value_in_another_shape_is_counted(bad):
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.bad_days = [{"calendarDate": "2030-03-10", "heartRate": bad}]
    assert run(garmin, storage) == [unreadable(len(garmin.ranges), "daily summary")]


def test_a_renamed_group_of_values_is_reported():
    garmin = FakeGarmin([])
    garmin.get_daily_summaries = lambda start, end: {
        "data": [{**night, "pulse": {"restingValue": 48}} for night in every_night(start, end)]
    }
    (problem,) = run(garmin, Storage(":memory:"))
    assert "None of the 366 daily summary records has a resting heart rate." in problem


def test_weeks_of_only_cycling_are_not_a_problem():
    """Garmin then sends VO2 max records without the running part."""
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.get_daily_vo2_max = lambda start, end: [
        {"generic": None, "cycling": night} for night in every_night(start, end)
    ]
    assert run(garmin, storage) == []
    assert len(storage.daily()) == 366


def test_a_vo2_max_record_without_a_running_date_uses_the_cycling_one():
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.get_daily_vo2_max = lambda start, end: [
        {"generic": {"calendarDate": None}, "cycling": {"calendarDate": str(end)}}
    ]
    assert run(garmin, storage) == []


def test_a_renamed_vo2_max_value_is_counted_even_among_rides():
    garmin = FakeGarmin([])
    garmin.get_daily_vo2_max = lambda start, end: (
        [
            {"generic": {"calendarDate": str(end), "vo2Max": 50}, "cycling": None},
            {"generic": None, "cycling": {"calendarDate": str(start)}},
        ]
        if end == TODAY
        else []
    )
    assert run(garmin, Storage(":memory:")) == [unreadable(1, "VO2 max")]


def test_a_wrong_date_does_not_start_a_huge_refetch():
    garmin, storage = FakeGarmin([]), Storage(":memory:")
    garmin.bad_days = [{"calendarDate": "0001-01-01", "heartRate": {"restingValue": "?"}}]
    run(garmin, storage)
    assert storage.unread_since(["summary"]) == TODAY - timedelta(365)


def test_a_renamed_value_is_reported():
    garmin = FakeGarmin([])
    garmin.get_daily_sleep_summaries = lambda start, end: [
        {"calendarDate": night["calendarDate"], "sleepSeconds": 28000}
        for night in every_night(start, end)
    ]
    (problem,) = run(garmin, Storage(":memory:"))
    assert "None of the 366 sleep records has a sleep time." in problem


def test_values_garmin_sometimes_leaves_out_are_not_a_problem():
    without_load = [activity(i, "2030-03-12") for i in range(1, 9)]
    for record in without_load[1:]:
        del record["activityTrainingLoad"]
    assert run(FakeGarmin(without_load), Storage(":memory:")) == []


def test_an_activity_with_a_list_as_its_id_does_not_stop_the_sync():
    storage = Storage(":memory:")
    run(FakeGarmin([activity(1, "2030-03-12")]), storage)
    garmin = FakeGarmin(
        [activity(1, "2030-03-12"), {**activity(2, "2030-03-13"), "activityId": [2]}]
    )
    assert run(garmin, storage) == [unreadable(1, "activity")]
    assert garmin.ranges[-1][1] == TODAY


def test_an_id_sent_as_text_is_not_checked_for_deletion():
    storage = Storage(":memory:")
    garmin = FakeGarmin([{**activity(1, "2030-03-12"), "activityId": "1"}])
    run(garmin, storage)
    run(garmin, storage)
    assert storage.activities()["id"].tolist() == [1]


def test_fractions_of_a_second_do_not_break_reading():
    storage = Storage(":memory:")
    odd = {**activity(2, "2030-03-13"), "startTimeLocal": "2030-03-13 08:00:00.5"}
    run(FakeGarmin([activity(1, "2030-03-12"), odd]), storage)
    assert storage.activities()["started_at"].dt.hour.tolist() == [8, 8]


@pytest.mark.parametrize("duration", [1e13, -1e13])
def test_an_impossible_number_is_counted_and_does_not_stop_the_calculations(duration):
    storage = Storage(":memory:")
    odd = {**activity(1, "2030-03-14"), "duration": duration}
    assert run(FakeGarmin([odd]), storage) == [unreadable(1, "activity")]
    assert TrainingHistory(storage.activities(), TODAY).hours_between(TODAY, TODAY) == 0
