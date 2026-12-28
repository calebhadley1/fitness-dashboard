"""Groups Garmin's many activity types into the sports the goals depend on."""

from typing import Literal, get_args

type Sport = Literal["Run", "Bike", "Swim", "Strength", "Other"]
SPORTS: list[Sport] = list(get_args(Sport.__value__))

# Garmin's names that the words below do not catch.
_RUN = {"virtual_run", "ultra_run", "obstacle_run"}
_BIKE = {"virtual_ride", "bmx", "cyclocross", "e_bike_fitness", "e_bike_mountain"}

# Garmin has no type for a HYROX class, and saves it as one of these.
CLASS_TYPES = {"hiit", "indoor_cardio"}


def sport_of(type_key: str) -> Sport:
    if "running" in type_key or type_key in _RUN:
        return "Run"
    if "biking" in type_key or "cycling" in type_key or type_key in _BIKE:
        return "Bike"
    if "swimming" in type_key:
        return "Swim"
    if type_key == "strength_training":
        return "Strength"
    return "Other"
