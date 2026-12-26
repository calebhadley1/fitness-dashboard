"""Command line: sync, and open the dashboard."""

import argparse
import logging
import sys
from datetime import date

from fitness_dashboard import app, config
from fitness_dashboard.failures import SourceFailed


def main() -> int:
    parser = argparse.ArgumentParser(prog="fitness-dashboard")
    commands = parser.add_subparsers(dest="command", required=True)
    sync = commands.add_parser("sync", help="fetch new Garmin data")
    sync.add_argument(
        "--since", type=date.fromisoformat, help="also fetch back to this day (YYYY-MM-DD)"
    )
    commands.add_parser("show", help="open the dashboard")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("garmin_personal_api").setLevel(logging.WARNING)  # One line per request.

    try:
        if args.command == "show":
            return app.show_dashboard()
        app.run_sync(args.since)
    except (config.ConfigError, SourceFailed) as e:
        print(e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
