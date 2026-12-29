import subprocess
from datetime import date, datetime, time, timedelta
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from fitness_dashboard import config
from fitness_dashboard.dashboard import main
from fitness_dashboard.dashboard.charts.hours import hours_chart
from fitness_dashboard.dashboard.charts.long_run import long_run_chart
from fitness_dashboard.dashboard.charts.season import season_chart
from fitness_dashboard.dashboard.sections import sync_button
from fitness_dashboard.dashboard.theme import LIGHT
from fitness_dashboard.dashboard.views.metrics import RANGES
from fitness_dashboard.planning.races import Race
from fitness_dashboard.store.records import Activity, Summary
from fitness_dashboard.store.storage import Storage

NOW = datetime.combine(date.today(), time(8))
METRICS = "views/metrics.py"
THIS_WEEK = "views/this_week.py"


@pytest.fixture
def storage(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config.load_races, "__defaults__", (tmp_path / "races.toml",))
    monkeypatch.setattr(config.load_plan, "__defaults__", (tmp_path / "plan.toml",))
    with Storage(config.DB_PATH) as storage:
        yield storage


def open_page(path: str = "views/goals.py") -> AppTest:
    app = AppTest.from_file(str(Path(main.__file__)), default_timeout=30).run()
    return app.switch_page(path).run()


def test_page_explains_an_empty_database(storage):
    page = open_page()
    assert not page.exception
    assert "No finished sync" in page.warning[0].value


def press_sync(monkeypatch, run) -> AppTest:
    page = AppTest.from_file(str(Path(main.__file__)), default_timeout=30).run()
    monkeypatch.setattr(sync_button.subprocess, "run", run)
    page.button(key="sync_now").click().run()
    assert not page.exception
    assert not page.button(key="sync_now").disabled
    return page


def test_sync_button_runs_the_command_once_and_shows_the_new_data(storage, monkeypatch):
    commands = []

    def sync(command, **_):
        commands.append(command)
        with Storage(config.DB_PATH) as synced:  # Another thread than the test's.
            synced.record_sync(datetime.now(), [])
        return subprocess.CompletedProcess(command, 0, "", "")

    page = press_sync(monkeypatch, sync)
    assert commands == [sync_button.COMMAND]
    assert not page.warning and not page.error
    assert page.caption[0].value.startswith("Synced")
    page.run()
    assert len(commands) == 1


def test_sync_button_shows_why_it_failed_until_a_sync_works(storage, monkeypatch):
    storage.record_sync(datetime.now(), [])
    results = [(1, "Line\n" * 9 + "Made-up outage\n"), (0, "")]

    def sync(command, **_):
        code, stderr = results.pop(0)
        return subprocess.CompletedProcess(command, code, "", stderr)

    page = press_sync(monkeypatch, sync)
    assert "The sync failed" in page.error[0].value
    assert page.code[0].value.splitlines() == ["Line"] * 4 + ["Made-up outage"]
    assert page.caption[0].value.startswith("Synced")  # The stored data is still shown.
    page.button(key="sync_now").click().run()
    assert not page.error


def test_sync_button_starts_a_command_that_exists():
    result = subprocess.run([*sync_button.COMMAND, "--help"], capture_output=True, text=True)
    assert result.returncode == 0
    assert "Fetch new Garmin data" in result.stdout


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


def test_goals_compares_each_race_with_the_recent_training(storage):
    today = date.today()
    storage.save_activities(
        [
            Activity(
                id=1,
                started_at=NOW - timedelta(2),
                type="running",
                duration_s=3630,
                distance_m=9500,
            ),
            Activity(
                id=2,
                started_at=NOW - timedelta(80),
                type="road_biking",
                duration_s=3600,
                distance_m=25000,
            ),
        ]
    )
    storage.record_sync(datetime.now(), ["Made-up problem."])
    (config.DB_PATH.parent / "races.toml").write_text(
        f'[[race]]\nname="Tri"\nkind="triathlon"\ndate={today + timedelta(15)}\n'
        f"distances_km={{Bike=36}}\n"
        f'[[race]]\nname="Other race"\ndate={today + timedelta(73)}\nestimated=true\n'
    )
    page = open_page()
    assert not page.exception
    assert page.title[0].value == "Goals"
    assert page.warning[0].value == "Made-up problem."
    assert [race.value for race in page.metric] == ["2 wk 1 d", "About 10 wk"]
    assert any("estimated date" in c.value for c in page.caption)
    (parts,) = page.dataframe
    run, ride = NOW - timedelta(2), NOW - timedelta(80)
    assert parts.value.astype(object).where(parts.value.notna(), None).to_numpy().tolist() == [
        ["Swim", "1.5 km (0.93 mi)", "Never recorded", None, ""],
        ["Bike", "36 km (22.4 mi)", f"None. Last on {ride:%b} {ride.day}, {ride.year}", None, ""],
        [
            "Run",
            "10 km (6.2 mi)",
            f"9.5 km (5.9 mi), {run:%b} {run.day}",
            95,
            "6:22 /km (10:15 /mi)",
        ],
    ]
    assert any("Runs straight after a ride, last 8 weeks: 0" in c.value for c in page.caption)
    assert any("`kind`" in c.value for c in page.caption)


def test_goals_shows_the_classes_for_hyrox(storage):
    storage.save_activities(
        [
            Activity(id=1, started_at=NOW - timedelta(3), type="hiit", duration_s=3000),
            Activity(
                id=2,
                started_at=NOW - timedelta(3),
                type="running",
                duration_s=1500,
                raw={"fastestSplit_1000": 299.6},
            ),
        ]
    )
    storage.record_sync(datetime.now(), [])
    (config.DB_PATH.parent / "races.toml").write_text(
        f'[[race]]\nname="H"\nkind="hyrox"\ndate={date.today() + timedelta(15)}\n'
    )
    page = open_page()
    assert not page.exception
    row = page.dataframe[0].value.iloc[0]
    assert row["Race"] == "8 × 1 km (0.6 mi)"
    assert row["Longest"] == "No distance recorded"
    assert any("Classes, last 8 weeks: 1," in c.value for c in page.caption)
    ran = NOW - timedelta(3)
    fastest = f"Fastest 1 km (0.6 mi) from Garmin, last 8 weeks: 5:00, on {ran:%b} {ran.day}."
    assert any(fastest in c.value for c in page.caption)


@pytest.mark.parametrize("text", ["", "[[race]\n"])
def test_goals_explains_missing_or_broken_races(storage, text):
    storage.record_sync(datetime.now(), [])
    (config.DB_PATH.parent / "races.toml").write_text(text)
    page = open_page()
    assert not page.exception
    assert "races.toml" in (page.error or page.info)[0].value


def write_plan(first: date, weeks: int, sessions: str = "") -> None:
    rows = ",".join(
        f"{{start={first + timedelta(7 * n)}, swim=1, bike=0, run=1, strength=1, class=1, "
        f'longest_run_km={6 + n}, note="Note {n}"}}'
        for n in range(weeks)
    )
    (config.DB_PATH.parent / "plan.toml").write_text(
        'easy_run_min_per_km=6\nrules=["Made-up rule."]\n[[phase]]\nname="Base"\n'
        f"weeks=[{rows}]\nsessions=[{sessions}]\n"
    )


def test_goals_shows_the_season_for_each_part(storage):
    monday = date.today() - timedelta(date.today().weekday())
    storage.save_activities([Activity(id=1, started_at=NOW, type="running", duration_s=1800)])
    storage.record_sync(datetime.now(), [])
    write_plan(monday, 3)
    (config.DB_PATH.parent / "races.toml").write_text(
        f'[[race]]\nname="In the plan"\ndate={monday + timedelta(16)}\nestimated=true\n'
        f'[[race]]\nname="After the plan"\ndate={monday + timedelta(90)}\n'
    )
    page = open_page()
    assert not page.exception
    weeks = page.dataframe[0].value
    assert weeks["Planned"].to_list() == ["4 hours"] * 3
    assert weeks["Done"].to_list() == ["30 min", "", ""]
    assert weeks["Status"].to_list() == ["This week", "Ahead", "Ahead"]
    page.segmented_control[0].set_value("Swim").run()
    assert not page.exception
    assert page.dataframe[0].value["Done"].to_list() == ["0 min", "", ""]


@pytest.mark.parametrize("plan_starts_in_weeks", [0, 30])  # The race is two weeks away.
def test_goals_shows_the_long_runs_before_a_half_marathon(storage, plan_starts_in_weeks):
    monday = date.today() - timedelta(date.today().weekday())
    storage.record_sync(datetime.now(), [])
    write_plan(monday + timedelta(7 * plan_starts_in_weeks), 3)
    race_day = monday + timedelta(16)
    (config.DB_PATH.parent / "races.toml").write_text(
        f'[[race]]\nname="Half"\nkind="half marathon"\ndate={race_day}\n'
    )
    page = open_page()
    assert not page.exception
    second = monday + timedelta(7)
    expected = f"before the race week is 7 km (4.3 mi), in the week of {second:%b} {second.day}."
    assert any(expected in c.value for c in page.caption) == (plan_starts_in_weeks == 0)
    assert any("Fastest 10 km" in c.value and "none recorded" in c.value for c in page.caption)


def test_goals_says_when_the_season_is_not_synced(storage):
    monday = date.today() - timedelta(date.today().weekday())
    storage.record_sync(datetime.now() - timedelta(20), [])
    write_plan(monday - timedelta(7), 3)
    page = open_page()
    assert not page.exception
    assert any("Your last sync was on" in c.value for c in page.caption)


def test_goals_shows_the_season_without_races_and_races_without_the_plan(storage):
    storage.record_sync(datetime.now(), [])
    write_plan(date.today() - timedelta(date.today().weekday()), 2)
    races = config.DB_PATH.parent / "races.toml"
    races.write_text("[[race]\n")
    page = open_page()
    assert "races.toml" in page.error[0].value
    assert page.subheader[0].value == "Season"
    races.write_text(f'[[race]]\nname="Tri"\ndate={date.today() + timedelta(15)}\n')
    (config.DB_PATH.parent / "plan.toml").write_text("[[phase]\n")
    page = open_page()
    assert "plan.toml" in page.error[0].value
    assert page.metric[0].value == "2 wk 1 d"


def test_the_season_chart_marks_only_races_inside_the_plan():
    weeks = pd.DataFrame(
        {
            "week": pd.date_range("2030-03-04", periods=3, freq="7D"),
            "phase": "Base",
            "note": "",
            "planned": 4.0,
            "done": [3.0, 1.0, None],
            "status": ["Over", "This week", "Ahead"],
            "current": [False, True, False],
        }
    )
    races = [
        Race(name="Last day", date=date(2030, 3, 24), estimated=True),
        Race(name="Day after", date=date(2030, 3, 25)),
    ]
    drawn = str(season_chart(weeks, races, LIGHT).to_dict())
    assert "Last day, estimated date" in drawn
    assert "Day after" not in drawn


def test_the_long_run_chart_says_what_was_run():
    weeks = pd.DataFrame(
        {
            "week": pd.date_range("2030-03-04", periods=4, freq="7D"),
            "planned_km": 8.0,
            "done_km": [21.2, None, 5.0, None],
            "status": ["Over", "Over", "This week", "Ahead"],
        }
    )
    pointer = long_run_chart(weeks, 21.1, LIGHT).layer[-1]
    assert pointer.data["result"].to_list() == [
        "21.2 km (13.2 mi)",
        "None",
        "5 km (3.1 mi), this week",
        "Ahead",
    ]


def test_this_week_opens_first_and_compares_plan_with_done(storage):
    monday = date.today() - timedelta(date.today().weekday())
    storage.save_activities(
        [
            Activity(id=1, started_at=NOW, type="running", duration_s=3500, distance_m=5000),
            Activity(id=2, started_at=NOW, type="hiit", duration_s=1800),
            Activity(id=3, started_at=NOW, type="pilates", duration_s=3600),
            Activity(id=4, started_at=NOW, type="strength_training", duration_s=7200),
        ]
    )
    storage.record_sync(datetime.now(), [])
    write_plan(monday - timedelta(7), 6)
    page = AppTest.from_file(str(Path(main.__file__)), default_timeout=30).run()
    assert not page.exception
    assert page.title[0].value == "This week"
    assert page.metric[0].value == "2 hours 28 min"  # The second hour of strength is extra.
    assert page.metric[2].value == "5 km (3.1 mi)"
    week, coming = page.dataframe
    assert week.value[["Sport", "Left"]].to_numpy().tolist() == [
        ["Swim", "1 hour"],
        ["Run", "Done"],
        ["Strength", "Done"],
        ["Class", "30 min"],
    ]
    assert coming.value["Note"].to_list() == ["Note 2", "Note 3", "Note 4"]
    captions = " ".join(c.value for c in page.caption)
    assert "Base, week 2 of 6 · Note 1" in captions
    assert "Limit for your next run: 5.5 km (3.4 mi)" in captions
    assert "Not in the plan: pilates 1 hour" in captions
    assert "Made-up rule." in page.markdown[0].value


def test_this_week_shows_today_and_the_weeks_sessions(storage):
    today = date.today()
    monday = today - timedelta(today.weekday())
    tomorrow = today + timedelta(1)
    storage.save_activities(
        [Activity(id=1, started_at=NOW, type="lap_swimming", duration_s=3000, raw={})]
    )
    storage.record_sync(datetime.now(), [])
    write_plan(
        monday,
        2,
        f'{{day="{today:%a}", name="Drills", part="Swim", steps="Made-up steps"}},'
        f'{{day="{tomorrow:%a}", name="Easy run", part="Run"}},'
        f'{{day="{tomorrow:%a}", name="Lifting", part="Strength"}},'
        f'{{day="{tomorrow:%a}", name="Class", part="Class"}}',
    )
    (config.DB_PATH.parent / "races.toml").write_text(f'[[race]]\nname="Tri"\ndate={today}\n')
    page = open_page(THIS_WEEK)
    assert not page.exception
    assert page.subheader[0].value == f"Today, {today:%A}"
    assert page.info[0].value == "Race day: Tri"
    assert [m.value for m in page.markdown[:2]] == ["**Drills**, 1 hour", "Made-up steps"]
    sessions = page.table[0].value.set_index("Session")
    assert sessions.loc["Drills", "Result"] == "Done, 50 min"
    assert len(sessions) == 4


@pytest.mark.parametrize("workout", ["", ', workout=[{name="Easy", length="10 min"}]'])
def test_this_week_exports_only_if_there_is_a_workout(storage, workout):
    storage.record_sync(datetime.now(), [])
    sessions = (
        f'{{day="Mon", name="Laps", part="Swim"{workout}}},{{day="Tue", name="Jog", part="Run"}},'
        '{day="Wed", name="Lifting", part="Strength"},{day="Thu", name="Class", part="Class"}'
    )
    write_plan(date.today() - timedelta(date.today().weekday()), 1, sessions)
    page = open_page(THIS_WEEK)
    assert not page.exception
    labels = [button.proto.label for button in page.get("download_button")]
    assert labels == (["Export workouts for the watch"] if workout else [])


def test_this_week_warns_when_todays_run_is_above_the_limit(storage):
    today = date.today()
    storage.save_activities(
        [
            Activity(id=1, started_at=NOW - timedelta(9), type="running", distance_m=5000),
            Activity(id=2, started_at=NOW - timedelta(1), type="lap_swimming", duration_s=1800),
        ]
    )
    storage.record_sync(datetime.now(), [])
    other = f"{today + timedelta(1):%a}"
    write_plan(
        today - timedelta(today.weekday()),
        1,
        f'{{day="{today:%a}", name="Long run", part="Run", longest_run=true}},'
        + ",".join(
            f'{{day="{other}", name="{part}", part="{part}"}}'
            for part in ("Swim", "Strength", "Class")
        ),
    )
    page = open_page(THIS_WEEK)
    assert not page.exception
    assert "above your limit of 5.5 km (3.4 mi)" in page.warning[0].value


def test_this_week_still_works_with_broken_races(storage):
    storage.record_sync(datetime.now(), [])
    write_plan(date.today() - timedelta(date.today().weekday()), 2)
    (config.DB_PATH.parent / "races.toml").write_text("[[race]\n")
    page = open_page(THIS_WEEK)
    assert not page.exception
    assert "races.toml" in page.error[0].value
    assert page.metric[0].value == "0 min"


def test_this_week_calls_an_empty_day_a_rest_day(storage):
    today = date.today()
    storage.record_sync(datetime.now(), [])
    other = f"{today + timedelta(1):%a}"
    parts = ("Swim", "Run", "Strength", "Class")
    write_plan(
        today - timedelta(today.weekday()),
        1,
        ",".join(f'{{day="{other}", name="{part}", part="{part}"}}' for part in parts),
    )
    page = open_page(THIS_WEEK)
    assert not page.exception
    assert "Rest day" in page.info[0].value


def test_this_week_moves_between_weeks(storage):
    monday = date.today() - timedelta(date.today().weekday())
    storage.record_sync(datetime.now(), [])
    write_plan(monday - timedelta(7), 3)
    page = open_page(THIS_WEEK)
    _, previous, current, following = page.button  # The first is Sync now.
    assert current.disabled
    page = previous.click().run()
    assert page.metric[1].value == "Week over"
    assert "Short by" in page.dataframe[0].value
    assert page.button[1].disabled
    page = page.button[2].click().run()
    page = page.button[3].click().run()
    assert page.metric[1].label == "Starts in"
    assert page.button[3].disabled
    assert not page.exception


@pytest.mark.parametrize("weeks_away", [3, -10])
def test_this_week_opens_on_the_nearest_week_outside_the_plan(storage, weeks_away):
    monday = date.today() - timedelta(date.today().weekday())
    storage.record_sync(datetime.now(), [])
    write_plan(monday + timedelta(7 * weeks_away), 2)
    page = open_page(THIS_WEEK)
    assert not page.exception
    assert page.metric[1].label == ("Starts in" if weeks_away > 0 else "Days left")


@pytest.mark.parametrize("text", ["", "[[phase]\n"])
def test_this_week_explains_a_missing_or_broken_plan(storage, text):
    storage.record_sync(datetime.now(), [])
    (config.DB_PATH.parent / "plan.toml").write_text(text)
    page = open_page(THIS_WEEK)
    assert not page.exception
    assert "plan.toml" in (page.error or page.info)[0].value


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
