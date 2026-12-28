from datetime import date

import pytest
from typer.testing import CliRunner

from fitness_dashboard import app, cli
from fitness_dashboard.failures import SourceFailed


@pytest.fixture(autouse=True)
def quiet_logging(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "setup_logging", lambda: None)


@pytest.mark.parametrize(
    ("args", "since"),
    [(["sync"], None), (["sync", "--since", "2020-03-04"], date(2020, 3, 4))],
)
def test_sync_passes_the_day_on(
    monkeypatch: pytest.MonkeyPatch, args: list[str], since: date | None
) -> None:
    asked: list[date | None] = []
    monkeypatch.setattr(app, "run_sync", asked.append)

    assert CliRunner().invoke(cli.cli, args).exit_code == 0
    assert asked == [since]


def test_sync_rejects_a_day_it_cannot_read(monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[date | None] = []
    monkeypatch.setattr(app, "run_sync", asked.append)

    assert CliRunner().invoke(cli.cli, ["sync", "--since", "March"]).exit_code == 2
    assert asked == []


def test_an_expected_failure_is_a_message(monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(since: date | None) -> None:
        raise SourceFailed("Made-up outage")

    monkeypatch.setattr(app, "run_sync", fail)
    result = CliRunner().invoke(cli.cli, ["sync"])

    assert result.exit_code == 1
    assert result.stderr == "Made-up outage\n"


def test_show_exits_as_the_dashboard_did(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(app, "show_dashboard", lambda: 3)

    assert CliRunner().invoke(cli.cli, ["show"]).exit_code == 3
