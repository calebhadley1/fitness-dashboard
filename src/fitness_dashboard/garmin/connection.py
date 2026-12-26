"""Signing in to Garmin, and retrying requests that fail."""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

import requests
from garmin_personal_api import GarminPersonalApiClient, PersonalApiAuthenticator
from requests.adapters import HTTPAdapter
from urllib3.util import Retry

from fitness_dashboard.garmin.errors import translated_errors
from fitness_dashboard.garmin.source import GarminSource


@contextmanager
def connect(api_key: str, token_cache: Path) -> Generator[GarminSource]:
    """Sign in and yield the source. Raises SourceFailed if Garmin refuses."""
    with (
        translated_errors(),
        PersonalApiAuthenticator(bearer_token_cache_file=token_cache, session=_session()) as auth,
    ):
        token = auth.obtain_token(api_key)
    client = GarminPersonalApiClient(token.access_token, session=_session())
    with client:
        yield GarminSource(client)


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
