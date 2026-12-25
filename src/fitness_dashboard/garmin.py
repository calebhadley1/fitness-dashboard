"""The connection to Garmin. Only this module knows Garmin's client and its errors."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import requests
from garmin_personal_api import (
    GarminPersonalApiClient,
    GarminPersonalApiError,
    HttpError,
    PersonalApiAuthenticator,
)
from requests.adapters import HTTPAdapter
from urllib3.util import Retry


class GarminError(Exception):
    """Garmin could not be reached, or refused the request."""


@contextmanager
def connect(api_key: str, token_cache: Path) -> Iterator[GarminPersonalApiClient]:
    """Sign in and yield a client. Its failures inside the block become GarminError."""
    try:
        with PersonalApiAuthenticator(bearer_token_cache_file=token_cache) as auth:
            token = auth.obtain_token(api_key)
        with GarminPersonalApiClient(token.access_token, session=_session()) as client:
            yield client
    except HttpError as e:
        hint = " The API key may have expired." if e.status_code in (401, 403) else ""
        raise GarminError(f"Garmin answered {e.status_code}.{hint}") from e
    except (GarminPersonalApiError, requests.RequestException) as e:
        raise GarminError(f"Could not reach Garmin: {type(e).__name__}") from e


def _session() -> requests.Session:
    """Retry rate limits and server errors, waiting as long as Garmin asks."""
    retry = Retry(
        total=4,
        backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET",),
        raise_on_status=False,
    )
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    return session
