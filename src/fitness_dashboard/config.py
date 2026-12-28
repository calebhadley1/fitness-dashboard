"""Where things live, and the settings read from git-ignored files."""

import os
import tomllib
from pathlib import Path

from dotenv import dotenv_values
from pydantic import BaseModel, ValidationError

from fitness_dashboard.models.plan import Plan
from fitness_dashboard.models.races import Races

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DB_PATH = DATA / "fitness.db"
TOKEN_CACHE = DATA / "bearer-token.json"
RACES_PATH = ROOT / "private" / "races.toml"
PLAN_PATH = ROOT / "private" / "plan.toml"
KEY_NAME = "GARMIN_PERSONAL_API_KEY"


class ConfigError(Exception):
    """A setting is missing or unusable."""


def api_key(env_file: Path = ROOT / ".env") -> str:
    key = (os.environ.get(KEY_NAME) or dotenv_values(env_file).get(KEY_NAME) or "").strip()
    if not key:
        raise ConfigError(f"{KEY_NAME} is not set. Add it to {env_file}.")
    return key


def load_races(path: Path = RACES_PATH) -> Races:
    """Read the races. No file means no races yet."""
    return _load(path, Races)


def load_plan(path: Path = PLAN_PATH) -> Plan:
    """Read the season plan. No file means no plan yet."""
    return _load(path, Plan)


def _load[M: BaseModel](path: Path, model: type[M]) -> M:
    if not path.exists():
        return model()
    try:
        return model.model_validate(tomllib.loads(path.read_text()))
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path.name} is not valid: {e}") from e
    except ValidationError as e:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
            for error in e.errors()
        )
        raise ConfigError(
            f"{path.name} is not valid: {problems}. Write dates without quotes, like 2027-05-01."
        ) from e
