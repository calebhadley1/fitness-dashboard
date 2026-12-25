"""How an adapter reports that its service failed. The rest of the code knows only this."""


class SourceFailed(Exception):
    """The source could not be reached, or refused the request. The text is shown to the user."""
