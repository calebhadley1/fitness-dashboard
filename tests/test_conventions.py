"""Rules of AGENTS.md that neither Ruff nor Pyright can check."""

import ast
from pathlib import Path

import fitness_dashboard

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
    assert not found, f"Use a Frame from models/frames.py instead of pd.DataFrame: {found}"


def test_a_plain_frame_is_found():
    assert plain_frames("def f(a: int, *, b: pd.DataFrame | None) -> int: ...") == [1]
    assert plain_frames("def f() -> 'pd.DataFrame': ...") == [1]
    assert plain_frames("def f(a: Frame[Daily]) -> int:\n    b: pd.DataFrame = g()") == []
