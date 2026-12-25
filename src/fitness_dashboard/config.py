"""Where things live, and the settings read from git-ignored files."""

import os
import tomllib
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DB_PATH = DATA / "fitness.db"
TOKEN_CACHE = DATA / "bearer-token.json"
RACES_PATH = ROOT / "private" / "races.toml"
KEY_NAME = "GARMIN_PERSONAL_API_KEY"


class ConfigError(Exception):
    """A setting is missing or unusable."""


@dataclass(frozen=True)
class Race:
    name: str
    day: date
    target: str | None = None
    estimated: bool = False  # The organizer has not confirmed the date.


def api_key(env_file: Path = ROOT / ".env") -> str:
    key = (os.environ.get(KEY_NAME) or dotenv_values(env_file).get(KEY_NAME) or "").strip()
    if not key:
        raise ConfigError(f"{KEY_NAME} is not set. Add it to {env_file}.")
    return key


def load_races(path: Path = RACES_PATH) -> list[Race]:
    """Read the races, soonest first. No file means no races yet."""
    if not path.exists():
        return []
    try:
        rows = tomllib.loads(path.read_text()).get("race", [])
        races = [
            Race(r["name"], r["date"], r.get("target"), r.get("estimated", False)) for r in rows
        ]
    except (tomllib.TOMLDecodeError, KeyError, TypeError, AttributeError) as e:
        raise ConfigError(f"{path.name} is not valid: {e}") from e
    if any(type(r.day) is not date for r in races):
        raise ConfigError(f"{path.name}: write dates without quotes, like 2027-05-01")
    return sorted(races, key=lambda r: r.day)
