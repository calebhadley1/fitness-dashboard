"""Where things live, and the settings read from git-ignored files."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict

from fitness_dashboard.planning.plan import Plan
from fitness_dashboard.planning.races import Races

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DB_PATH = DATA / "fitness.db"
WORKOUTS = DATA / "workouts"
TOKEN_CACHE = DATA / "bearer-token.json"
RACES_PATH = ROOT / "private" / "races.toml"
PLAN_PATH = ROOT / "private" / "plan.toml"


class ConfigError(Exception):
    """A setting is missing or unusable."""


class Settings(BaseSettings):
    """Read from environment variables, then from `.env`."""

    model_config = SettingsConfigDict(env_file=ROOT / ".env", hide_input_in_errors=True)

    garmin_personal_api_key: SecretStr = Field(min_length=1)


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
