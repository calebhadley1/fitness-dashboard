"""Where log messages go and which ones are shown."""

import logging


def setup_logging() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("garmin_personal_api").setLevel(logging.WARNING)  # One line per request.
