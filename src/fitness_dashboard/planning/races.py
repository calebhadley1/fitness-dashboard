"""The races the owner trains for."""

from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from fitness_dashboard.sports import Sport

type Kind = Literal["half marathon", "hyrox", "triathlon"]

type Km = Annotated[float, Field(gt=0, allow_inf_nan=False)]

# The sources are in knowledge/. HYROX has eight runs of 1 km.
DISTANCES_KM: dict[Kind, dict[Sport, Km]] = {
    "half marathon": {"Run": 21.1},
    "hyrox": {"Run": 8},
    "triathlon": {"Swim": 1.5, "Bike": 40, "Run": 10},
}


class Race(BaseModel):
    model_config = ConfigDict(frozen=True)

    name: str
    day: Annotated[date, Field(alias="date", strict=True)]
    kind: Kind | None = None
    target: str | None = None
    estimated: bool = False  # The organizer has not confirmed the date.
    distances_km: dict[Sport, Km] = {}  # Where the course differs from the usual distance.

    def countdown(self, today: date) -> str:
        weeks, days = divmod((self.day - today).days, 7)
        return f"About {weeks} wk" if self.estimated else f"{weeks} wk {days} d"

    @property
    def distances(self) -> dict[Sport, Km]:
        """How far the race goes in each sport, in km."""
        return (DISTANCES_KM[self.kind] if self.kind else {}) | self.distances_km

    @property
    def notes(self) -> str:
        notes = [f"{self.day:%b %d, %Y}"]
        if self.estimated:
            notes.append("estimated date")
        if self.target:
            notes.append(f"target {self.target}")
        return " · ".join(notes)


class Races(BaseModel):
    """The contents of races.toml, where each race is a `[[race]]` table."""

    race: list[Race] = []

    def on(self, day: date) -> list[Race]:
        return [race for race in self.race if race.day == day]

    def upcoming(self, today: date) -> list[Race]:
        """Races from today on, soonest first."""
        return sorted((r for r in self.race if r.day >= today), key=lambda r: r.day)
