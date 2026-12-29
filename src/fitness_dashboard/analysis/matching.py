"""Which training was done for which planned session."""

from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import date
from typing import Literal, Self

from fitness_dashboard.planning.sessions import Part, PlannedSession

type Status = Literal["Done", "Partly done", "Missed", "Not synced yet", "Today", "To do"]


@dataclass(frozen=True)
class Training:
    """Everything done for one part of the plan on one day."""

    part: Part
    day: date
    minutes: float


@dataclass(frozen=True)
class SessionResult:
    planned: PlannedSession
    done: Training | None

    def status(self, today: date, synced_on: date) -> Status:
        if self.done:
            return "Done" if self.done.minutes * 2 >= self.planned.minutes else "Partly done"
        if self.planned.day < today:
            # Until a later day's sync, the session may have been done without showing up here.
            return "Missed" if self.planned.day < synced_on else "Not synced yet"
        return "Today" if self.planned.day == today else "To do"


@dataclass(frozen=True)
class WeekResult:
    sessions: list[SessionResult]
    extra: list[Training]  # Belongs to no session.
    race: list[Training]  # On a race day, and not planned as a session.

    @classmethod
    def match(
        cls,
        planned: list[PlannedSession],
        trainings: Iterable[Training],
        race_days: Collection[date] = (),
    ) -> Self:
        """Give each session the training that fits it best.

        A race fills no session planned for another day.
        """
        left = list(trainings)
        pairs = [
            (session, training)
            for session in planned
            for training in left
            if session.part == training.part
            and (session.day == training.day or training.day not in race_days)
        ]
        done: dict[PlannedSession, Training] = {}
        for session, training in sorted(pairs, key=lambda pair: _mismatch(*pair)):
            if session not in done and training in left:
                done[session] = training
                left.remove(training)
        return cls(
            sessions=[SessionResult(session, done.get(session)) for session in planned],
            extra=[training for training in left if training.day not in race_days],
            race=[training for training in left if training.day in race_days],
        )


def _mismatch(session: PlannedSession, training: Training) -> tuple[int, int, float]:
    """How badly they fit. The best pairs are matched first.

    Less than planned on the right day is a session cut short. More than twice as much is more
    likely another session that was moved.
    """
    days = abs((training.day - session.day).days)
    too_long = training.minutes > 2 * session.minutes
    too_short = training.minutes * 2 < session.minutes
    if days == 0:
        rank = 2 if too_long else 0
    else:
        rank = 3 if too_long or too_short else 1
    return rank, days, abs(training.minutes - session.minutes)
