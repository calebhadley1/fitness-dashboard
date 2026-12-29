"""Recent training, compared with what a race asks for."""

from collections.abc import Mapping
from datetime import date, timedelta
from typing import Literal, NamedTuple

import pandas as pd

from fitness_dashboard.analysis.frames import RaceParts
from fitness_dashboard.sports import CLASS_TYPES, Sport
from fitness_dashboard.store.frames import Activities, Frame

WEEKS = 8  # Our own choice: long enough to include a long session after an easy week.
STRAIGHT_AFTER = pd.Timedelta(minutes=30)  # Time to change, but not to rest.

FASTEST: dict[Literal[1, 10], str] = {
    1: Activities.fastest_1km_s,
    10: Activities.fastest_10km_s,
}


class FastestRun(NamedTuple):
    seconds: float
    day: date


class RacePreparation:
    """The activities of the last weeks, seen from today."""

    def __init__(self, activities: Frame[Activities], today: date) -> None:
        self.since = today - timedelta(7 * WEEKS - 1)
        day = activities[Activities.started_at].dt.normalize()
        # A watch with a wrong clock can date an activity in the future.
        self._all = activities[day <= pd.Timestamp(today)]
        self._recent = activities[day.between(pd.Timestamp(self.since), pd.Timestamp(today))]

    def parts(self, distances_km: Mapping[Sport, float]) -> Frame[RaceParts]:
        """For each sport of a race, its distance beside the longest recent session."""
        rows = []
        for sport, race_km in distances_km.items():
            mine = self._recent[self._recent[Activities.sport] == sport]
            longest = mine[mine[Activities.distance_m] > 0].nlargest(1, Activities.distance_m)
            ever = self._all[self._all[Activities.sport] == sport]
            row = None if longest.empty else longest.iloc[0]
            rows.append(
                {
                    RaceParts.sport: sport,
                    RaceParts.race_km: race_km,
                    RaceParts.longest_km: None if row is None else row["distance_m"] / 1000,
                    RaceParts.duration_s: None if row is None else row["duration_s"],
                    RaceParts.day: None if row is None else row["started_at"],
                    RaceParts.last_day: ever[Activities.started_at].max(),
                }
            )
        return RaceParts.validate(pd.DataFrame(rows))

    def fastest_run(self, km: Literal[1, 10]) -> FastestRun | None:
        """Garmin's fastest time over this distance, which can be a stretch of a longer run."""
        times = self._recent.loc[self._recent[Activities.sport] == "Run", FASTEST[km]]
        times = times[times > 0]
        if times.empty:
            return None
        started_at = self._recent.loc[times.idxmin(), Activities.started_at]
        return FastestRun(float(times.min()), started_at.date())

    def runs_off_the_bike(self) -> int:
        """Runs that started straight after a ride."""
        start = self._recent[Activities.started_at]
        sport = self._recent[Activities.sport]
        length = pd.to_timedelta(self._recent[Activities.duration_s].fillna(0), unit="s")
        rides_end = (start + length)[sport == "Bike"]
        return sum(
            bool((run - rides_end).between(pd.Timedelta(0), STRAIGHT_AFTER).any())
            for run in start[sport == "Run"]
        )

    def classes(self) -> int:
        return int(self._recent[Activities.type].isin(CLASS_TYPES).sum())
