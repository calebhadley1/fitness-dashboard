from pathlib import Path

import pytest

from fitness_dashboard.config import ConfigError, Settings, load_settings

NAME = "GARMIN_PERSONAL_API_KEY"


@pytest.fixture(autouse=True)
def no_real_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(NAME, raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", tmp_path / ".env")


def write_env_file(tmp_path: Path, key: str) -> None:
    (tmp_path / ".env").write_text(f"{NAME}={key}\nSOMETHING_ELSE=1\n")


@pytest.mark.parametrize(
    ("variable", "expected"),
    [(None, "from-file"), ("", "from-file"), (" from-variable ", "from-variable")],
)
def test_the_environment_wins_unless_empty(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str | None, expected: str
) -> None:
    if variable is not None:
        monkeypatch.setenv(NAME, variable)

    write_env_file(tmp_path, "from-file")

    assert load_settings().garmin_personal_api_key.get_secret_value() == expected


@pytest.mark.parametrize("key", ["", '"   "'])
def test_an_empty_key_is_a_config_error(tmp_path: Path, key: str) -> None:
    write_env_file(tmp_path, key)

    with pytest.raises(ConfigError, match=NAME.lower()):
        load_settings()


def test_no_env_file_is_a_config_error() -> None:
    with pytest.raises(ConfigError, match=NAME.lower()):
        load_settings()


def test_printing_the_settings_hides_the_key(tmp_path: Path) -> None:
    write_env_file(tmp_path, "made-up-key")
    settings = load_settings()

    assert "made-up-key" not in f"{settings!r} {settings}"
