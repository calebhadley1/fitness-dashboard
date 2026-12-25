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


class Client(GarminPersonalApiClient):
    def has_activity(self, activity_id: int) -> bool:
        """Whether the activity still exists. Any answer but "not found" is a GarminError."""
        try:
            self.get_activity(activity_id)
        except HttpError as e:
            if e.status_code == 404:
                return False
            raise _explain(e) from e
        except (GarminPersonalApiError, requests.RequestException) as e:
            raise _explain(e) from e
        return True


@contextmanager
def connect(api_key: str, token_cache: Path) -> Iterator[Client]:
    """Sign in and yield a client. Its failures inside the block become GarminError."""
    try:
        with PersonalApiAuthenticator(
            bearer_token_cache_file=token_cache, session=_session()
        ) as auth:
            token = auth.obtain_token(api_key)
        client = Client(token.access_token, session=_session())
        with client:
            yield client
    except (GarminPersonalApiError, requests.RequestException) as e:
        raise _explain(e) from e


def _explain(error: Exception) -> GarminError:
    if isinstance(error, HttpError):
        hint = " The API key may have expired." if error.status_code in (401, 403) else ""
        return GarminError(f"Garmin answered {error.status_code}.{hint}")
    return GarminError(f"Could not reach Garmin: {type(error).__name__}")


def _session() -> requests.Session:
    """Retry lost connections, rate limits and server errors, waiting as long as Garmin asks.

    The scheduled sync often runs as the computer wakes, before the network is up.
    """
    retry = Retry(
        total=5,  # About a minute in all.
        backoff_factor=2,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=("GET", "POST"),
        raise_on_status=False,
    )
    session = requests.Session()
    for scheme in ("https://", "http://"):
        session.mount(scheme, HTTPAdapter(max_retries=retry))
    return session
