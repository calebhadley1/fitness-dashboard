"""Rules that hold for any input. Hypothesis makes up the inputs and looks for one that fails."""

import json
from datetime import date, timedelta
from typing import get_args

from fake_garmin import FakeGarmin, activity
from hypothesis import assume, given, settings
from hypothesis import strategies as st

from fitness_dashboard.analysis import RacePreparation, RecoveryHistory, TrainingHistory
from fitness_dashboard.analysis.matching import Training, WeekResult
from fitness_dashboard.app import sync_all
from fitness_dashboard.garmin.source import GarminSource
from fitness_dashboard.ingestion.sync import ActivitySync, DailySync
from fitness_dashboard.planning.sessions import (
    WEEKDAYS,
    Part,
    PlannedSession,
    Session,
    round_to_5,
    size,
)
from fitness_dashboard.store.storage import Storage

TODAY = date(2030, 3, 15)
MONDAY = date(2030, 3, 11)
PARTS = get_args(Part.__value__)
EASY_PACE = 6  # Minutes per km.

# The first example loads pandas, which takes longer than the limit for one example.
settings.register_profile("no deadline", settings(), deadline=None)
settings.load_profile("no deadline")


def once_a_day(*values):
    """Rows of a part, a weekday and `values`. A part has at most one a day."""
    rows = st.tuples(st.sampled_from(PARTS), st.integers(0, 6), *values)
    return st.lists(rows, max_size=9, unique_by=lambda row: row[:2])


@given(
    rows=once_a_day(st.floats(0.05, 1), st.integers(0, 60)),
    hours=st.fixed_dictionaries(
        {part: st.integers(0, 900).map(lambda n: n / 60) for part in PARTS}
    ),
    longest_km=st.integers(0, 30),
)
def test_the_sessions_of_a_part_add_up_to_its_hours(rows, hours, longest_km):
    assume(round_to_5(longest_km * EASY_PACE) <= round(hours["Run"] * 60))  # The plan checks this.
    longest = next((row for row in rows if row[0] == "Run"), None)
    sessions = [
        Session(
            day=WEEKDAYS[row[1]],
            name="Made-up",
            part=row[0],
            share=row[2],
            at_least=row[3],
            longest_run=row is longest,
        )
        for row in rows
    ]
    planned = size(sessions, MONDAY, hours, longest_km, EASY_PACE)

    assert all(session.minutes > 0 for session in planned)
    for part in {session.part for session in sessions}:
        assert sum(s.minutes for s in planned if s.part == part) == round(hours[part] * 60)


@given(
    planned=once_a_day(st.integers(5, 300)),
    done=once_a_day(st.integers(0, 300)),
    race_days=st.sets(st.integers(0, 6), max_size=2),
)
def test_every_training_is_counted_exactly_once(planned, done, race_days):
    sessions = [
        PlannedSession(MONDAY + timedelta(day), "Made-up", part, minutes, None, "")
        for part, day, minutes in planned
    ]
    trainings = {Training(part, MONDAY + timedelta(day), minutes) for part, day, minutes in done}
    result = WeekResult.match(sessions, trainings, {MONDAY + timedelta(day) for day in race_days})

    matched = [session.done for session in result.sessions if session.done]
    counted = [*matched, *result.extra, *result.race]
    assert len(counted) == len(trainings)
    assert set(counted) == trainings


# What JSON can hold, and values close to what we expect.
VALUES = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.floats()
    | st.sampled_from([1e13, -1e13])  # Overflows as a duration.
    | st.text(max_size=6)
    | st.sampled_from(["2030-03-01", "2030-03-01 08:00:00", "0001-01-01 00:00:00", "4:40"]),
    lambda inner: (
        st.lists(inner, max_size=2)
        | st.dictionaries(st.sampled_from(["value", "typeKey", "calendarDate"]), inner, max_size=2)
    ),
    max_leaves=4,
)
ACTIVITY = {
    **activity(1, "2030-03-14"),
    "activityName": "Made-up",
    "distance": 5000.0,
    "isParent": False,
    "fastestSplit_1000": 300.0,
}
DAY = {"calendarDate": "2030-03-14"}
SUMMARY = {**DAY, "heartRate": {"restingValue": 50}, "movement": {}, "stress": {}}
NIGHT = {**DAY, "sleepTimeSeconds": 27000, "sleepScores": {"overall": {"value": 80}}}
HRV = {**DAY, "lastNightAvg": 50, "baseline": {"balancedLow": 40, "balancedUpper": 60}}
VO2 = {"generic": {**DAY, "vo2MaxPreciseValue": 50.0}}


def odd(record):
    """The record with one or two values replaced, as they would arrive over the network."""
    change = st.dictionaries(st.sampled_from(list(record)), VALUES, min_size=1, max_size=2)
    return change.map(lambda changed: json.loads(json.dumps({**record, **changed})))


@settings(max_examples=500)  # Enough to try every kind of value in every place.
@given(odd(ACTIVITY))
def test_no_odd_activity_stops_the_sync_or_the_calculations(record):
    source = GarminSource(FakeGarmin([record, activity(2, "2030-03-13")]), sleep=lambda _: None)
    with Storage(":memory:") as storage:
        for _ in range(2):  # The second sync starts from what the first one stored.
            ActivitySync(source, storage).run(TODAY)
        training = TrainingHistory(storage.activities(), TODAY)
        races = RacePreparation(storage.activities(), TODAY)

    assert training.weekly_hours(2)["hours"].sum() >= 1  # The other activity is still there.
    training.balance()
    training.rolling_load(28)
    training.run_limit_km()
    races.fastest_run(1)


@given(odd(SUMMARY), odd(NIGHT), odd(HRV), odd(VO2))
def test_no_odd_day_stops_the_sync_or_the_averages(summary, night, hrv, vo2):
    garmin = FakeGarmin([])
    garmin.get_daily_summaries = lambda start, end: {"data": [summary]}
    garmin.get_daily_sleep_summaries = lambda start, end: [night]
    garmin.get_daily_hrv_summaries = lambda start, end: {"hrvSummaries": [hrv]}
    garmin.get_daily_vo2_max = lambda start, end: [vo2]
    source = GarminSource(garmin, sleep=lambda _: None)
    with Storage(":memory:") as storage:
        for _ in range(2):
            DailySync(source, storage).run(TODAY)
        RecoveryHistory(storage.daily(), TODAY).recent_days(28)


class UnreliableGarmin(FakeGarmin):
    """Has a record for every day, and stops answering after a number of requests."""

    answers: int | None = None

    def _answer(self) -> None:
        if self.answers == 0:
            raise ConnectionError
        if self.answers:
            self.answers -= 1

    def search_activities(self, **kwargs):
        self._answer()
        return super().search_activities(**kwargs)

    def get_daily_summaries(self, start_date, end_date):
        self._answer()
        days = (start_date + timedelta(n) for n in range((end_date - start_date).days + 1))
        return {"data": [{"calendarDate": str(d), "heartRate": {"restingValue": 50}} for d in days]}

    def get_daily_sleep_summaries(self, start_date, end_date):
        self._answer()
        return []

    def get_daily_hrv_summaries(self, start_date, end_date):
        self._answer()
        return None


@given(
    answers=st.integers(0, 110),  # A year of days takes about 60 requests, and `since` more.
    days_ago=st.lists(st.integers(0, 700), max_size=6),
    since=st.none() | st.integers(0, 700).map(lambda n: TODAY - timedelta(n)),
)
def test_an_interrupted_sync_ends_with_the_same_data_after_the_next(answers, days_ago, since):
    garmin = UnreliableGarmin(
        [activity(n, str(TODAY - timedelta(ago))) for n, ago in enumerate(days_ago, start=1)]
    )
    source = GarminSource(garmin, sleep=lambda _: None)
    with Storage(":memory:") as interrupted, Storage(":memory:") as uninterrupted:
        sync_all(source, uninterrupted, TODAY, since)
        garmin.answers = answers
        try:
            sync_all(source, interrupted, TODAY, since)
        except ConnectionError:
            pass
        # The next sync starts from the last stored day, so it would never fill a gap.
        assert (interrupted.daily()["day"].diff().dropna() == timedelta(1)).all()
        garmin.answers = None
        sync_all(source, interrupted, TODAY, since)

        assert interrupted.activities().equals(uninterrupted.activities())
        assert interrupted.daily().equals(uninterrupted.daily())
