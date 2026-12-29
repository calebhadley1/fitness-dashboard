from datetime import date, timedelta

import pytest
from tables import activities

from fitness_dashboard.analysis import TrainingHistory
from fitness_dashboard.analysis.matching import Training, WeekResult
from fitness_dashboard.config import ROOT, ConfigError, load_plan
from fitness_dashboard.planning.sessions import WEEKDAYS, PlannedSession, Session, size

MONDAY = date(2030, 3, 11)
SESSIONS = [
    Session(day="Sun", name="Short run", part="Run", at_least=15),
    Session(day="Tue", name="Long run", part="Run", longest_run=True),
    Session(day="Mon", name="Drills", part="Swim", share=0.4, at_least=30),
    Session(day="Thu", name="Distance", part="Swim", share=0.6),
]


@pytest.mark.parametrize(
    ("run", "km", "swim", "minutes"),
    [
        (1.5, 11, 1.5, {"Drills": 35, "Long run": 65, "Distance": 55, "Short run": 25}),
        (1, 8, 1, {"Long run": 60, "Distance": 60}),  # Too little left for the other two
        (1, 12, 0, {"Long run": 60}),  # Never more than the week's hours
        (0, 0, 0, {}),
        (0.5, 0, 0, {"Short run": 30}),  # No long run this week
        (62 / 60, 10, 0, {"Long run": 62}),  # Two minutes are no session
    ],
)
def test_sessions_are_sized_from_the_hours(run, km, swim, minutes):
    planned = size(SESSIONS, MONDAY, {"Run": run, "Swim": swim}, km, easy_pace=6)
    assert {s.name: s.minutes for s in planned} == minutes
    assert [s.day for s in planned] == sorted(s.day for s in planned)


@pytest.mark.parametrize("shares", [(0.9, 0.1), (0.33, 0.33, 0.34), (0.3, 0.3, 0.2, 0.2)])
def test_no_session_is_shorter_than_a_few_minutes(shares):
    sessions = [
        Session(day=day, name=day, part="Swim", share=share)
        for day, share in zip(WEEKDAYS, shares, strict=False)
    ]
    for total in range(5, 200):
        minutes = [s.minutes for s in size(sessions, MONDAY, {"Swim": total / 60}, 0, easy_pace=6)]
        assert sum(minutes) == total
        assert min(minutes) > 2


def test_the_example_fills_every_hour():
    plan = load_plan(ROOT / "plan.example.toml")
    for week in plan.weeks:
        assert sum(s.minutes for s in plan.sessions(week)) == week.total * 60
    assert [s.name for s in plan.sessions(plan.weeks[2])] == ["Easy run", "Easy swim"]


def results(*rows: tuple[str, str, float | None], race_days=()):
    plan = load_plan(ROOT / "plan.example.toml")
    week = plan.weeks[1]  # From Monday, February 8, 2027.
    return (
        TrainingHistory(activities(*rows), week.start)
        .week(week)
        .sessions(plan.sessions(week), race_days)
    )


def statuses(result, today=date(2027, 2, 11), synced_on=None):
    return {r.planned.name: r.status(today, synced_on or today) for r in result.sessions}


def test_sessions_without_training():
    assert statuses(results()) == {
        "Strength": "Missed",
        "Long run": "Missed",
        "Bike intervals": "Missed",
        "Swim": "Today",
        "Class": "To do",
        "Long ride": "To do",
        "Run off the bike": "To do",
    }


def test_a_session_done_on_another_day_counts():
    result = results(
        ("2027-02-07 09:00", "strength_training", 3600),  # Sunday before
        ("2027-02-09 09:00", "strength_training", 3600),  # Planned on Monday
        ("2027-02-12 09:00", "strength_training", 1200),
        ("2027-02-14 09:00", "road_biking", 1200),  # Under half of the long ride
        ("2027-02-13 09:00", "hiit", 3000),
        ("2027-02-10 09:00", "pilates", 3600),
    )
    found = statuses(result)
    assert (found["Strength"], found["Class"]) == ("Done", "Done")
    assert found["Long ride"] == "Partly done"
    assert found["Bike intervals"] == "Missed"
    assert result.sessions[0].done.day == date(2027, 2, 9)
    assert [(t.part, t.day.day, t.minutes) for t in result.extra] == [("Strength", 12, 20)]


def test_a_session_is_not_missed_before_a_later_sync():
    found = statuses(results(), synced_on=date(2027, 2, 9))
    assert (found["Strength"], found["Long run"]) == ("Missed", "Not synced yet")
    assert (found["Bike intervals"], found["Swim"]) == ("Not synced yet", "Today")


@pytest.mark.parametrize(
    ("done", "session", "missed"),
    [
        (("2027-02-13 09:00", "road_biking", 3300), "Long ride", "Bike intervals"),
        (("2027-02-14 09:00", "running", 2700), "Long run", "Run off the bike"),
        # Cut short on its own day, although the other session is as long.
        (("2027-02-14 09:00", "road_biking", 1800), "Long ride", "Bike intervals"),
        # Long, but there is nothing else it could be.
        (("2027-02-10 09:00", "road_biking", 9000), "Bike intervals", "Long ride"),
    ],
)
def test_training_goes_to_the_session_it_fits(done, session, missed):
    found = statuses(results(done), today=date(2027, 2, 15))
    assert (found[session], found[missed]) == ("Done", "Missed")


def test_a_race_does_not_fill_sessions_of_other_days():
    sunday = date(2027, 2, 14)
    result = results(
        ("2027-02-14 07:00", "open_water_swimming", 2100),
        ("2027-02-14 08:00", "road_biking", 4200),
        race_days={sunday},
    )
    found = statuses(result, today=date(2027, 2, 15))
    assert (found["Swim"], found["Long ride"]) == ("Missed", "Done")
    assert [(t.part, t.minutes) for t in result.race] == [("Swim", 35)]
    assert result.extra == []


def test_training_in_two_recordings_is_one_session():
    result = results(
        ("2027-02-09 08:00", "running", 600),
        ("2027-02-09 08:15", "running", 2100),
        ("2027-02-10 08:00", "running", None),
    )
    assert statuses(result)["Long run"] == "Done"
    assert statuses(result)["Run off the bike"] == "To do"
    assert result.sessions[1].done.minutes == 45


GOOD = '{day="Mon", name="A", part="Swim"}, {day="Tue", name="B", part="Run", longest_run=true}'


def test_a_longest_run_must_fit_the_hours(tmp_path):
    path = tmp_path / "plan.toml"
    week = "{start=2030-03-11, swim=1, bike=0, run=1, strength=0, class=0, longest_run_km=11}"
    path.write_text(
        f'easy_run_min_per_km=6\n[[phase]]\nname="Base"\nweeks=[{week}]\nsessions=[{GOOD}]\n'
    )
    with pytest.raises(
        ConfigError, match=r"2030-03-11: a run of 11 km \(6.8 mi\) takes about 1 hour 5 min"
    ):
        load_plan(path)


@pytest.mark.parametrize(
    ("sessions", "problem"),
    [
        (GOOD, None),
        (GOOD.replace("Tue", "Tues"), "Input should be"),
        (GOOD.replace("Swim", "Class"), "no session for Swim"),
        (GOOD.replace('"Swim"', '"Swim", share=0.5'), "add up to 0.50"),
        (GOOD.replace('"Swim"', '"Swim", longest_run=true'), "its part is Swim"),
        (GOOD + ', {day="Tue", name="C", part="Run"}', "two sessions on one day"),
        (GOOD + ', {day="Wed", name="C", part="Run", longest_run=true}', "have longest_run"),
        (GOOD.replace("name", "nam"), "nam"),
    ],
)
def test_a_mistake_in_the_sessions_is_explained(tmp_path, sessions, problem):
    path = tmp_path / "plan.toml"
    week = "{start=2030-03-11, swim=1, bike=0, run=1, strength=0, class=0, longest_run_km=6}"
    text = f'[[phase]]\nname="Base"\nweeks=[{week}]\nsessions=[{sessions}]\n'
    path.write_text(text)
    if problem is None:
        with pytest.raises(ConfigError, match="easy_run_min_per_km"):
            load_plan(path)
        path.write_text("easy_run_min_per_km = 10\n" + text)  # Fills the whole hour.
        assert len(load_plan(path).phase[0].sessions) == 2
        return
    with pytest.raises(ConfigError, match=problem):
        load_plan(path)


@pytest.mark.parametrize(("minutes", "status"), [(30, "Done"), (29, "Partly done")])
def test_half_the_time_is_enough(minutes, status):
    result = match([(0, 60)], [(0, minutes)])
    assert result.sessions[0].status(MONDAY, MONDAY) == status


@pytest.mark.parametrize(
    ("planned", "done", "matched"),
    [
        # Twice as long is still the session of that day. More is likely the other one, moved.
        ([(0, 60), (2, 120)], (0, 120), 0),
        ([(0, 60), (2, 120)], (0, 121), 2),
        # The nearest day, then the closest length.
        ([(0, 60), (3, 60)], (2, 60), 3),
        ([(0, 40), (4, 60)], (2, 58), 4),
        ([(0, 60), (4, 40)], (2, 58), 0),
        # On another day, half as long still counts as moved. Less fits a nearer length better.
        ([(0, 120), (4, 50)], (1, 60), 0),
        ([(0, 122), (4, 50)], (1, 60), 4),
    ],
)
def test_training_goes_to_the_nearest_day_and_length(planned, done, matched):
    result = match(planned, [done])
    assert [s.planned.day.weekday() for s in result.sessions if s.done] == [matched]


def match(planned: list[tuple[int, int]], done: list[tuple[int, int]]) -> WeekResult:
    """Runs, each with its weekday and minutes."""
    return WeekResult.match(
        [PlannedSession(MONDAY + timedelta(d), "Run", "Run", m, None, "") for d, m in planned],
        [Training("Run", MONDAY + timedelta(d), m) for d, m in done],
    )


@pytest.mark.parametrize(("hours", "names"), [(50 / 60, ["A", "B"]), (49 / 60, ["A"])])
def test_a_session_needs_5_minutes(hours, names):
    sessions = [
        Session(day="Mon", name="A", part="Swim", share=0.9),
        Session(day="Tue", name="B", part="Swim", share=0.1),
    ]
    assert [s.name for s in size(sessions, MONDAY, {"Swim": hours}, 0, 6)] == names
