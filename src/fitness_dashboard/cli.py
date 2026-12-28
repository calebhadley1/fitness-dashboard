"""Command line: sync, and open the dashboard."""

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


@cli.command()
def sync(
    since: Annotated[
        datetime | None,
        typer.Option(formats=["%Y-%m-%d"], help="Also fetch back to this day."),
    ] = None,
) -> None:
    """Fetch new Garmin data."""
    try:
        app.run_sync(since.date() if since else None)
    except (config.ConfigError, SourceFailed) as e:
        typer.echo(e, err=True)
        raise typer.Exit(1) from e


@cli.command()
def show() -> None:
    """Open the dashboard."""
    raise typer.Exit(app.show_dashboard())
