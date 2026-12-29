"""The commands as they really run: from Garmin's answers to the page, and the server itself."""

import os
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

import pytest
from fake_garmin import FakeGarmin, activity
from streamlit.testing.v1 import AppTest
from typer.testing import CliRunner

from fitness_dashboard import cli, config, garmin
from fitness_dashboard.dashboard import main
from fitness_dashboard.failures import SourceFailed

TODAY = str(date.today())


@pytest.fixture
def sync(tmp_path, monkeypatch):
    """Runs the sync command against a fake Garmin."""
    monkeypatch.setattr(cli, "setup_logging", lambda: None)
    monkeypatch.setattr(config, "DATA", tmp_path)
    monkeypatch.setattr(config, "DB_PATH", tmp_path / "test.db")
    monkeypatch.setattr(config, "TOKEN_CACHE", tmp_path / "token.json")
    monkeypatch.setattr(config.load_races, "__defaults__", (tmp_path / "races.toml",))
    monkeypatch.setattr(config.load_plan, "__defaults__", (tmp_path / "plan.toml",))
    monkeypatch.setenv("GARMIN_PERSONAL_API_KEY", "made-up")

    def run(client: FakeGarmin | None):
        @contextmanager
        def connect(api_key, token_cache):
            assert (api_key, token_cache) == ("made-up", tmp_path / "token.json")
            if client is None:
                raise SourceFailed("Made-up outage")
            yield garmin.GarminSource(client, sleep=lambda _: None)

        monkeypatch.setattr(garmin, "connect", connect)
        return CliRunner().invoke(cli.cli, ["sync"])

    return run


def open_metrics() -> AppTest:
    page = AppTest.from_file(str(Path(main.__file__)), default_timeout=30).run()
    page = page.switch_page("views/metrics.py").run()
    assert not page.exception
    return page


def test_a_sync_reaches_the_page(sync):
    swim = {**activity(2, TODAY, "lap_swimming"), "duration": 1800.0}
    result = sync(FakeGarmin([activity(1, TODAY), swim, {"activityId": 3}]))
    assert result.exit_code == 0, result.output

    page = open_metrics()
    assert page.caption[0].value.startswith(f"Synced {datetime.now():%b %d, %Y}")
    # The unreadable activity is reported, and the others are still shown.
    assert "Could not fully read 1 activity record" in page.warning[0].value
    last_7_days = page.dataframe[0].value.set_index("Sport")["Last 7 days"]
    assert (last_7_days["Run"], last_7_days["Swim"]) == ("1 hour", "30 min")


def test_a_failed_sync_keeps_what_the_page_showed(sync):
    sync(FakeGarmin([activity(1, TODAY)]))
    before = open_metrics()
    result = sync(None)

    assert (result.exit_code, result.stderr) == (1, "Made-up outage\n")
    after = open_metrics()
    assert after.caption[0].value == before.caption[0].value
    assert after.dataframe[0].value.equals(before.dataframe[0].value)


def test_only_this_computer_can_open_the_dashboard():
    """The page has no login. This starts the real server, but opens no page."""
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    server = subprocess.Popen(
        [sys.executable, "-m", "fitness_dashboard.cli", "show"],
        env={**os.environ, "STREAMLIT_SERVER_PORT": str(port)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,  # So that the server it starts can be stopped with it.
    )
    try:
        deadline = time.monotonic() + 30
        while not _answers("127.0.0.1", port):
            assert server.poll() is None and time.monotonic() < deadline, "It did not start."
            time.sleep(0.1)
        assert not _answers(_network_address(), port)
    finally:
        os.killpg(server.pid, signal.SIGKILL)  # At once, so nothing is left running.
        server.wait(10)


def _answers(host: str, port: int) -> bool:
    try:
        socket.create_connection((host, port), timeout=2).close()
    except OSError:
        return False
    return True


def _network_address() -> str:
    """The address other computers would use. Sends nothing: UDP only looks up the route."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 9))  # Reserved for documentation.
        except OSError:
            pytest.skip("This computer has no network, so nothing else could reach it.")
        return probe.getsockname()[0]
