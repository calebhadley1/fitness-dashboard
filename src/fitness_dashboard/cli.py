"""Command line: sync, review a week, export workouts, and open the dashboard."""

from datetime import date, datetime
from typing import Annotated

import typer

from fitness_dashboard import app
from fitness_dashboard.config import ConfigError
from fitness_dashboard.failures import NothingToExport, NothingToReview, SourceFailed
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
    except SourceFailed as e:
        typer.echo(e, err=True)
        raise typer.Exit(1) from e


@cli.command()
def review(
    week: Annotated[
        datetime | None,
        typer.Option(formats=["%Y-%m-%d"], help="Any day of the week to review."),
    ] = None,
) -> None:
    """Print the facts about the last finished week as JSON."""
    try:
        facts = app.review_week(date.today(), week.date() if week else None)
    except (ConfigError, NothingToReview) as e:
        typer.echo(e, err=True)
        raise typer.Exit(1) from e
    typer.echo(facts.model_dump_json(indent=2))


@cli.command()
def export(
    week: Annotated[
        datetime | None,
        typer.Option(formats=["%Y-%m-%d"], help="Any day of the week to export."),
    ] = None,
) -> None:
    """Write this week's workouts as files for the watch."""
    try:
        paths = app.export_workouts(date.today(), week.date() if week else None)
    except (ConfigError, NothingToExport) as e:
        typer.echo(e, err=True)
        raise typer.Exit(1) from e
    for path in paths:
        typer.echo(path)
    typer.echo("Copy them to GARMIN/NewFiles on the watch, over USB.")


@cli.command()
def show() -> None:
    """Open the dashboard."""
    raise typer.Exit(app.show_dashboard())


if __name__ == "__main__":
    cli()
