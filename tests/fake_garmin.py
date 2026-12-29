"""Stands in for the client of Garmin's API, with made-up data."""

from datetime import date

from garmin_personal_api import HttpError


def activity(id: int, day: str, type_key: str = "running") -> dict:
    return {
        "activityId": id,
        "startTimeLocal": f"{day} 08:00:00",
        "activityType": {"typeKey": type_key},
        "duration": 3600.0,
        "activityTrainingLoad": 100.0,
    }


class FakeGarmin:
    def __init__(self, activities: list[dict]) -> None:
        self.all = activities
        self.ranges: list[tuple[date, date]] = []
        self.hrv: int | None = 50
        self.fail_after: int | None = None
        self.unlisted: set[int] = set()  # Exist, but are missing from the search results.
        self.bad_days: list = []
        self.broken_checks: set[int] = set()

    def search_activities(self, *, start, limit, start_date):
        kept = [
            a
            for a in self.all
            if not start_date or not a or a.get("startTimeLocal", "9") >= str(start_date)
        ]
        return kept[start : start + limit]

    def get_activity(self, activity_id):
        exists = activity_id in self.unlisted or any(
            a.get("activityId") == activity_id for a in self.all
        )
        if activity_id in self.broken_checks or not exists:
            status = 403 if activity_id in self.broken_checks else 404
            raise HttpError(status_code=status, method="GET", url="", response_text="")
        return {}

    def get_daily_summaries(self, start_date, end_date):
        if self.fail_after == len(self.ranges):
            raise ConnectionError
        self.ranges.append((start_date, end_date))
        return {
            "data": [
                *self.bad_days,
                {"calendarDate": str(end_date), "heartRate": {"restingValue": 48}},
            ]
        }

    def get_daily_sleep_summaries(self, start_date, end_date):
        return [{"calendarDate": str(end_date), "sleepTimeSeconds": 27000, "sleepScores": None}]

    def get_daily_hrv_summaries(self, start_date, end_date):
        if self.hrv is None:
            return None
        usual = {"balancedLow": 40, "balancedUpper": 60}
        night = {"calendarDate": str(end_date), "lastNightAvg": self.hrv, "baseline": usual}
        return {"hrvSummaries": [night]}

    def get_daily_vo2_max(self, start_date, end_date):
        return []
