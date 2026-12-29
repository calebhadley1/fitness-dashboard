"""Rules of AGENTS.md that neither Ruff nor Pyright can check."""

import ast
import re
import socket
from pathlib import Path

import pytest
from pytest_socket import SocketConnectBlockedError

import fitness_dashboard
from fitness_dashboard import config

SOURCE = Path(fitness_dashboard.__file__).parent


def plain_frames(code: str) -> list[int]:
    """The lines where a function takes or returns a DataFrame without saying which columns."""
    lines = []
    for node in ast.walk(ast.parse(code)):
        if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            continue
        arguments = [a.annotation for a in ast.walk(node.args) if isinstance(a, ast.arg)]
        for annotation in filter(None, [*arguments, node.returns]):
            if "pd.DataFrame" in ast.unparse(annotation):
                lines.append(annotation.lineno)
    return lines


def test_every_table_in_a_signature_names_its_columns():
    found = [
        f"{path.relative_to(SOURCE)}:{line}"
        for path in SOURCE.rglob("*.py")
        for line in plain_frames(path.read_text())
    ]
    assert not found, f"Use a Frame from store/ or analysis/ instead of pd.DataFrame: {found}"


def test_a_plain_frame_is_found():
    assert plain_frames("def f(a: int, *, b: pd.DataFrame | None) -> int: ...") == [1]
    assert plain_frames("def f() -> 'pd.DataFrame': ...") == [1]
    assert plain_frames("def f(a: Frame[Daily]) -> int:\n    b: pd.DataFrame = g()") == []


HAND_WRITTEN = re.compile(r"\}[\"']? ?(km|h|hours?|min|mi)\b")  # Like f"{hours:.2f} h".


def test_times_and_distances_are_written_by_units():
    found = [
        f"{path.relative_to(SOURCE)}:{number}"
        for folder in ("analysis", "dashboard", "planning")
        for path in SOURCE.glob(f"{folder}/**/*.py")
        for number, line in enumerate(path.read_text().splitlines(), start=1)
        if HAND_WRITTEN.search(line)
    ]
    assert not found, f"Use units.py, which adds the minutes and the miles: {found}"


def test_a_hand_written_unit_is_found():
    assert HAND_WRITTEN.search('f"{hours:.2f} h"')
    assert HAND_WRITTEN.search('"{:.1f} km".format')
    assert not HAND_WRITTEN.search('f"{units.hours(done)} planned"')


@pytest.mark.filterwarnings("ignore:A test tried")
def test_a_test_cannot_reach_the_internet():
    with pytest.raises(SocketConnectBlockedError):
        socket.create_connection(("192.0.2.1", 80), timeout=1)  # Reserved for documentation.


def test_a_test_cannot_reach_the_owners_files():
    paths = {name: value for name, value in vars(config).items() if isinstance(value, Path)}
    used = [
        value for name, value in paths.items() if name not in ("ROOT", "PLAN_PATH", "RACES_PATH")
    ]
    used += [*config.load_plan.__defaults__, *config.load_races.__defaults__]
    used.append(config.Settings.model_config["env_file"])
    assert len(used) == 7
    assert not [path for path in used if path.is_relative_to(config.ROOT)]


OWN_SETUP = re.compile(r"setattr\(\s*config\b|\bis_parent\s*=")


def test_tests_share_their_setup():
    """Paths are set in conftest.py, and tables of activities come from tables.py."""
    tests = [path for path in Path(__file__).parent.glob("test_*.py") if path != Path(__file__)]
    assert len(tests) > 10
    assert not [path.name for path in tests if OWN_SETUP.search(path.read_text())]


def test_a_setup_of_its_own_is_found():
    assert OWN_SETUP.search('monkeypatch.setattr(config, "DATA", tmp_path)')
    assert OWN_SETUP.search("data.assign(is_parent=False)")
