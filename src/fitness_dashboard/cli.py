"""Command line: sync, open the dashboard, and schedule the daily sync."""

import argparse
import logging
import subprocess
import sys
from datetime import date, datetime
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

from fitness_dashboard import config, schedule
from fitness_dashboard.storage import Storage
from fitness_dashboard.sync import Sync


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


def run_sync(since: date | None) -> None:
    key = config.api_key()
    config.DATA.mkdir(mode=0o700, exist_ok=True)
    with PersonalApiAuthenticator(bearer_token_cache_file=config.TOKEN_CACHE) as auth:
        token = auth.obtain_token(key)
    with (
        GarminPersonalApiClient(token.access_token, session=_session()) as garmin,
        Storage(config.DB_PATH) as storage,
    ):
        Sync(garmin, storage).run(date.today(), since)
        storage.record_sync(datetime.now())


def main() -> int:
    parser = argparse.ArgumentParser(prog="fitness-dashboard")
    commands = parser.add_subparsers(dest="command", required=True)
    sync = commands.add_parser("sync", help="fetch new Garmin data")
    sync.add_argument(
        "--since", type=date.fromisoformat, help="fetch again from this day (YYYY-MM-DD)"
    )
    commands.add_parser("show", help="open the dashboard")
    plan = commands.add_parser("schedule", help="sync every day (macOS)")
    plan.add_argument("--hour", type=int, choices=range(24), default=9, metavar="0-23")
    plan.add_argument("--off", action="store_true", help="stop the daily sync")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("garmin_personal_api").setLevel(logging.WARNING)  # One line per request.

    try:
        if args.command == "sync":
            run_sync(args.since)
        elif args.command == "show":
            page = Path(__file__).with_name("dashboard.py")
            command = [sys.executable, "-m", "streamlit", "run", str(page)]
            return subprocess.call(command, cwd=config.ROOT)
        elif args.off:
            schedule.turn_off()
        else:
            schedule.turn_on(args.hour)
    except config.ConfigError as e:
        print(e, file=sys.stderr)
        return 1
    except HttpError as e:
        hint = " Your Garmin key may have expired." if e.status_code in (401, 403) else ""
        print(f"Garmin answered {e.status_code}.{hint}", file=sys.stderr)
        return 1
    except (GarminPersonalApiError, requests.RequestException) as e:
        print(f"Could not reach Garmin: {type(e).__name__}", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as e:
        print(f"launchctl failed: {e.stderr}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
