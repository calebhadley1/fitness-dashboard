from pathlib import Path

import pytest
from pydantic import ValidationError

from fitness_dashboard.config import Settings

NAME = "GARMIN_PERSONAL_API_KEY"


@pytest.fixture(autouse=True)
def no_real_key(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(NAME, raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", tmp_path / ".env")


def write_env_file(tmp_path: Path, key: str) -> None:
    (tmp_path / ".env").write_text(f"{NAME}={key}\n")


def load_key() -> str:
    return Settings.model_validate({}).garmin_personal_api_key.get_secret_value()


@pytest.mark.parametrize(
    ("variable", "expected"), [(None, "from-file"), ("from-variable", "from-variable")]
)
def test_the_environment_wins_over_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, variable: str | None, expected: str
) -> None:
    write_env_file(tmp_path, "from-file")
    if variable is not None:
        monkeypatch.setenv(NAME, variable)

    assert load_key() == expected


def test_an_empty_key_is_rejected(tmp_path: Path) -> None:
    write_env_file(tmp_path, "")

    with pytest.raises(ValidationError, match=NAME.lower()):
        load_key()


def test_a_missing_key_is_rejected() -> None:
    with pytest.raises(ValidationError, match=NAME.lower()):
        load_key()


def test_printing_the_settings_hides_the_key(tmp_path: Path) -> None:
    write_env_file(tmp_path, "made-up-key")
    settings = Settings.model_validate({})

    assert "made-up-key" not in f"{settings!r} {settings}"


def test_an_error_does_not_show_what_was_read(tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("MISSPELLED_KEY=made-up-key\n")

    with pytest.raises(ValidationError) as error:
        load_key()

    assert "made-up-key" not in str(error.value)
