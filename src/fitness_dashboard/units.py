"""How times, distances and paces are written for people."""

KM_PER_MILE = 1.609344


def hours(value: float) -> str:
    """Like "45 min" or "1 hour 30 min"."""
    return minutes(value * 60)


def minutes(value: float) -> str:
    whole, rest = divmod(round(value), 60)
    if not whole:
        return f"{rest} min"
    unit = "hour" if whole == 1 else "hours"
    return f"{whole} {unit} {rest} min" if rest else f"{whole} {unit}"


def distance(km: float, digits: int = 1) -> str:
    """Like "5 km (3.1 mi)"."""
    return f"{round(km, digits):g} km ({round(km / KM_PER_MILE, digits):g} mi)"


def pace(seconds_per_km: float) -> str:
    """Like "5:00 /km (8:03 /mi)"."""
    return f"{clock(seconds_per_km)} /km ({clock(seconds_per_km * KM_PER_MILE)} /mi)"


def speed(km_per_hour: float) -> str:
    """Like "25.0 km/h (15.5 mph)"."""
    return f"{km_per_hour:.1f} km/h ({km_per_hour / KM_PER_MILE:.1f} mph)"


def clock(seconds: float) -> str:
    """Minutes and seconds, like "23:05"."""
    whole, rest = divmod(round(seconds), 60)
    return f"{whole}:{rest:02d}"
