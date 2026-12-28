"""Where things live, and the settings read from git-ignored files."""

import tomllib
from pathlib import Path

from pydantic import BaseModel, Field, SecretStr, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from fitness_dashboard.models.plan import Plan
from fitness_dashboard.models.races import Races

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
DB_PATH = DATA / "fitness.db"
TOKEN_CACHE = DATA / "bearer-token.json"
RACES_PATH = ROOT / "private" / "races.toml"
PLAN_PATH = ROOT / "private" / "plan.toml"


class ConfigError(Exception):
    """A setting is missing or unusable."""


class Settings(BaseSettings):
    """Read from environment variables, then from `.env`."""

    model_config = SettingsConfigDict(
        env_file=ROOT / ".env", env_ignore_empty=True, extra="ignore", hide_input_in_errors=True
    )

    garmin_personal_api_key: SecretStr = Field(
        default=SecretStr(""), min_length=1, validate_default=True
    )

    @field_validator("garmin_personal_api_key", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value


def load_settings() -> Settings:
    try:
        return Settings()
    except ValidationError as e:
        names = ", ".join(str(error["loc"][0]).upper() for error in e.errors())
        raise ConfigError(f"{names} is not set or not valid. Check {ROOT / '.env'}.") from e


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
