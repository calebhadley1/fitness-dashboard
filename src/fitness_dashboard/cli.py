"""Command line: sync, and open the dashboard."""

from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated

import typer

from fitness_dashboard import app, config
from fitness_dashboard.failures import SourceFailed
from fitness_dashboard.logs import setup_logging

# Plain tracebacks, as in any other Python program.
cli = typer.Typer(add_completion=False, no_args_is_help=True, pretty_exceptions_enable=False)


@cli.callback()
def start() -> None:
    """Your Garmin training data, on a dashboard."""
    setup_logging()


@contextmanager
def expected_failures() -> Generator[None]:
    """Show a failure the user can act on as a message, not a traceback."""
    try:
        yield
    except (config.ConfigError, SourceFailed) as e:
        typer.echo(e, err=True)
        raise typer.Exit(1) from e


@cli.command()
def sync(
    since: Annotated[
        datetime | None,
        typer.Option(formats=["%Y-%m-%d"], help="Also fetch back to this day."),
    ] = None,
) -> None:
    """Fetch new Garmin data."""
    with expected_failures():
        app.run_sync(since.date() if since else None)


@cli.command()
def show() -> None:
    """Open the dashboard."""
    with expected_failures():
        raise typer.Exit(app.show_dashboard())
