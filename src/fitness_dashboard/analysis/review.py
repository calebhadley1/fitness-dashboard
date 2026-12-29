"""The facts for a weekly review."""

from datetime import date, timedelta

import pandas as pd

from fitness_dashboard.analysis.facts import (
    ComingWeekFacts,
    ExtraFacts,
    LongRunFacts,
    NextLongRunFacts,
    PartFacts,
    PastWeekFacts,
    RaceFacts,
    RecoveryFacts,
    SessionFacts,
    SyncFacts,
    WeekFacts,
)
from fitness_dashboard.analysis.frames import PartHours, Recovery
from fitness_dashboard.analysis.matching import WeekResult
from fitness_dashboard.analysis.recovery import RecoveryHistory
from fitness_dashboard.analysis.training import TrainingHistory
from fitness_dashboard.analysis.week import WeekProgress
from fitness_dashboard.planning.plan import Plan, PlannedWeek
from fitness_dashboard.planning.races import Races
from fitness_dashboard.planning.sessions import PARTS
from fitness_dashboard.store.frames import Activities, Daily, Frame
from fitness_dashboard.store.results import LastSync

WEEKS_BEFORE = 4
WEEKS_AFTER = 3


class WeekReview:
    """One week of the plan, with only the training and health known by its end."""

    def __init__(
        self,
        activities: Frame[Activities],
        daily: Frame[Daily],
        plan: Plan,
        races: Races,
        synced: LastSync | None,
        week: PlannedWeek,
        today: date,
    ) -> None:
        self._as_of = min(week.end, today)
        # Later training must not count for the limit of the next long run.
        known = activities[Activities.started_at].dt.normalize() <= pd.Timestamp(self._as_of)
        self._activities = activities[known]
        self._training = TrainingHistory(self._activities, self._as_of)
        self._recovery = RecoveryHistory(daily, self._as_of)
        self._plan = plan
        self._races = races
        self._synced = synced
        self._week = week
        self._today = today

    def facts(self) -> WeekFacts:
        week = self._week
        progress = self._training.week(week)
        done = progress.done_of_plan()
        race_days = {race.day for race in self._races.race}
        result = progress.sessions(self._plan.sessions(week), race_days)
        outside = progress.unplanned_hours()
        return WeekFacts(
            start=week.start,
            end=week.end,
            phase=self._plan.phase_label(week),
            note=week.note,
            planned_h=round(week.total, 2),
            done_of_plan_h=round(done, 2),
            done_of_plan_percent=round(100 * done / week.total) if week.total else None,
            parts=_parts(progress),
            sessions=self._sessions(result),
            extra=_extra(result),
            outside_the_plan_h={str(kind): round(hours, 2) for kind, hours in outside.items()},
            long_run=LongRunFacts(
                planned_km=week.longest_run_km,
                longest_km=_rounded(self._training.longest_run_km(week.start, week.end), 1),
            ),
            next_long_run=self._next_long_run(),
            recovery=self._recovery_facts(),
            weeks_before=self._weeks_before(),
            weeks_after=self._weeks_after(),
            races=[
                RaceFacts(
                    name=race.name,
                    day=race.day,
                    days_left=(race.day - self._today).days,
                    estimated=race.estimated,
                )
                for race in self._races.upcoming(self._today)
            ],
            sync=self._sync(),
        )

    def _sessions(self, result: WeekResult) -> list[SessionFacts]:
        synced_on = self._synced.finished_at.date() if self._synced else date.min
        return [
            SessionFacts(
                day=session.planned.day,
                name=session.planned.name,
                part=session.planned.part,
                planned_min=session.planned.minutes,
                status=session.status(self._today, synced_on),
                done_on=session.done.day if session.done else None,
                done_min=round(session.done.minutes) if session.done else None,
            )
            for session in result.sessions
        ]

    def _next_long_run(self) -> NextLongRunFacts | None:
        following = self._plan.week_of(self._week.end + timedelta(1))
        if following is None or not following.longest_run_km:
            return None
        days = [s.day for s in self._plan.sessions(following) if s.run_km is not None]
        day = days[0] if days else following.start
        return NextLongRunFacts(
            day=day,
            planned_km=following.longest_run_km,
            limit_km=TrainingHistory(self._activities, day).run_limit_km(),
        )

    def _recovery_facts(self) -> RecoveryFacts:
        average = self._recovery.average
        nights, below = self._recovery.hrv_nights(7)
        return RecoveryFacts(
            hrv_ms_7_days=_rounded(average(Recovery.hrv, 7), 1),
            hrv_ms_28_days=_rounded(average(Recovery.hrv, 28), 1),
            resting_hr_7_days=_rounded(average(Recovery.resting_hr, 7), 1),
            resting_hr_28_days=_rounded(average(Recovery.resting_hr, 28), 1),
            sleep_h_7_days=_rounded(average(Recovery.sleep_h, 7), 1),
            sleep_h_28_days=_rounded(average(Recovery.sleep_h, 28), 1),
            hrv_nights=nights,
            hrv_nights_below_range=below,
        )

    def _weeks_before(self) -> list[PastWeekFacts]:
        weeks = []
        for back in range(WEEKS_BEFORE, 0, -1):
            start = self._week.start - timedelta(7 * back)
            planned = self._plan.week_of(start)
            weeks.append(
                PastWeekFacts(
                    start=start,
                    planned_h=round(planned.total, 2) if planned else None,
                    trained_h=round(self._training.hours_between(start, start + timedelta(6)), 2),
                )
            )
        return weeks

    def _weeks_after(self) -> list[ComingWeekFacts]:
        return [
            ComingWeekFacts(
                start=week.start,
                phase=self._plan.phase_label(week),
                planned_h=round(week.total, 2),
                longest_run_km=week.longest_run_km,
                note=week.note,
            )
            for week in self._plan.weeks
            if 0 < (week.start - self._week.start).days <= 7 * WEEKS_AFTER
        ]

    def _sync(self) -> SyncFacts:
        if self._synced is None:
            return SyncFacts(finished_at=None, covers_the_week=False, problems=[])
        return SyncFacts(
            finished_at=self._synced.finished_at,
            covers_the_week=self._synced.finished_at.date() > self._week.end,
            problems=self._synced.problems,
        )


def _parts(progress: WeekProgress) -> list[PartFacts]:
    hours = progress.hours().round(2)
    return [
        PartFacts(
            part=part,
            planned_h=hours[PartHours.planned][part],
            done_h=hours[PartHours.done][part],
            missing_h=hours[PartHours.left][part],
        )
        for part in PARTS
    ]


def _extra(result: WeekResult) -> list[ExtraFacts]:
    return [
        ExtraFacts(
            part=training.part,
            day=training.day,
            minutes=round(training.minutes),
            on_race_day=on_race_day,
        )
        for trainings, on_race_day in ((result.extra, False), (result.race, True))
        for training in trainings
    ]


def _rounded(value: float | None, digits: int) -> float | None:
    return None if value is None else round(value, digits)
