"""Expected failures. Their text is shown to the user."""


class SourceFailed(Exception):
    """The source could not be reached, or refused the request.

    This is how an adapter reports it. The rest of the code knows only this.
    """


class NothingToReview(Exception):
    """The plan has no week to review for this day."""


class NothingToExport(Exception):
    """The plan has no workout to export for this week."""
