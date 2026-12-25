"""The adapter for Garmin's Personal API. Only this package knows Garmin's client and data."""

from fitness_dashboard.garmin.connection import connect
from fitness_dashboard.garmin.source import GarminSource

__all__ = ["GarminSource", "connect"]
