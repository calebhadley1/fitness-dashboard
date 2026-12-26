"""Turns the errors of Garmin's client into ours."""

from collections.abc import Generator
from contextlib import contextmanager

import requests
from garmin_personal_api import GarminPersonalApiError, HttpError

from fitness_dashboard.failures import SourceFailed


@contextmanager
def translated_errors() -> Generator[None]:
    try:
        yield
    except HttpError as e:
        hint = " The API key may have expired." if e.status_code in (401, 403) else ""
        raise SourceFailed(f"Garmin answered {e.status_code}.{hint}") from e
    except (GarminPersonalApiError, requests.RequestException) as e:
        raise SourceFailed(f"Could not reach Garmin: {type(e).__name__}") from e
