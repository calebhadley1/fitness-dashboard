"""What every test starts with."""

from collections.abc import Iterator
from pathlib import Path

import pytest

from fitness_dashboard import cli, config
from fitness_dashboard.store.storage import Storage


@pytest.fixture(autouse=True)
def only_made_up_data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """No test can read or change the owner's database, plan, races or API key."""
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "WORKOUTS", tmp_path / "workouts")
    monkeypatch.setattr(config, "TOKEN_CACHE", tmp_path / "token.json")
    monkeypatch.setattr(config.load_plan, "__defaults__", (tmp_path / "plan.toml",))
    monkeypatch.setattr(config.load_races, "__defaults__", (tmp_path / "races.toml",))
    monkeypatch.setitem(config.Settings.model_config, "env_file", tmp_path / ".env")
    monkeypatch.delenv("GARMIN_PERSONAL_API_KEY", raising=False)
    monkeypatch.setattr(cli, "setup_logging", lambda: None)


@pytest.fixture
def storage() -> Iterator[Storage]:
    """The database that the commands and the page use in this test."""
    with Storage(config.DB_PATH) as storage:
        yield storage
