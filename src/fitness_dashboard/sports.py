"""Groups Garmin's many activity types into the sports the goals depend on."""

SPORTS = ["Run", "Bike", "Swim", "Strength", "Other"]

_BIKE = {"virtual_ride", "bmx"}


def sport_of(type_key: str) -> str:
    if "running" in type_key or type_key == "virtual_run":
        return "Run"
    if "biking" in type_key or "cycling" in type_key or type_key in _BIKE:
        return "Bike"
    if "swimming" in type_key:
        return "Swim"
    if type_key == "strength_training":
        return "Strength"
    return "Other"
