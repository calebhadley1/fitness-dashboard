"""Command line: sync, open the dashboard, and schedule the daily sync."""

import argparse
import logging
import subprocess
import sys
from datetime import date

from fitness_dashboard import app, config, schedule
from fitness_dashboard.garmin import GarminError
from fitness_dashboard.sync import SyncError


def main() -> int:
    parser = argparse.ArgumentParser(prog="fitness-dashboard")
    commands = parser.add_subparsers(dest="command", required=True)
    sync = commands.add_parser("sync", help="fetch new Garmin data")
    sync.add_argument(
        "--since", type=date.fromisoformat, help="also fetch back to this day (YYYY-MM-DD)"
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
            app.run_sync(args.since)
        elif args.command == "show":
            return app.show_dashboard()
        elif args.off:
            schedule.turn_off()
            print("The daily sync is off.")
        else:
            schedule.turn_on(args.hour)
            print(f"Syncing every day at {args.hour:02d}:00.")
    except (config.ConfigError, GarminError, SyncError) as e:
        print(e, file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as e:
        print(f"launchctl failed: {e.stderr}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
